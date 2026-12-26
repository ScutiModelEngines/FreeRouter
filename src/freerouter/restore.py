"""Puts a backup back in two steps: checked and laid ready while the service runs, applied at its next start.

Every store keeps its state in memory, so a running service would write over the restored files.
"""
from __future__ import annotations

import io
import json
import shutil
import sqlite3
import zipfile
import zlib
from contextlib import suppress
from pathlib import Path

from .atomic_file import write_atomic
from .backup import FOLDER, MAX_FILE, Backups, restorable
from .errors import RouterError
from .sessionlog.seal import SECRET as SESSIONS_KEY
from .settings_db import SecretKeyError, SettingsDb

READY = "restore-ready"
MAX_FILES = 50
MAX_TOTAL = 100_000_000


def pack(files: dict[str, bytes]) -> bytes:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return packed.getvalue()


def unpack(data: bytes) -> dict[str, bytes]:
    """Only files a restore may write: any other entry, also one with a path, is skipped."""
    files: dict[str, bytes] = {}
    left = MAX_TOTAL
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for entry in archive.infolist():
                if not restorable(entry.filename):
                    continue
                with archive.open(entry) as file:
                    files[entry.filename] = file.read(min(MAX_FILE, left) + 1)  # the stated size can lie
                left -= len(files[entry.filename])
                if len(files[entry.filename]) > MAX_FILE or left < 0 or len(files) > MAX_FILES:
                    raise RouterError(413, "The backup is too large.")
    except (zipfile.BadZipFile, zlib.error, RuntimeError, EOFError, ValueError):
        raise RouterError(400, "This file is not a readable ZIP file.") from None
    return files


class Restores:
    def __init__(self, settings: SettingsDb, backups: Backups) -> None:
        self._settings = settings
        self._backups = backups

    def prepare(self, files: dict[str, bytes]) -> None:
        """Blocking. Checks the files, saves the state of now as a backup, then lays the files ready."""
        if "settings.db" not in files:
            raise RouterError(400, "This file holds no FreeRouter backup.")
        part = self._backups.new_part()
        try:
            for name, data in files.items():
                (part / name).write_bytes(data)
            self._check(part)
            self._backups.save("restore")
            ready = self._backups.folder / READY
            if ready.exists():
                shutil.rmtree(ready)
            part.rename(ready)
        finally:
            shutil.rmtree(part, ignore_errors=True)

    def _check(self, part: Path) -> None:
        try:
            for path in part.glob("*.json"):
                json.loads(path.read_bytes())
            saved = SettingsDb(part)
            for name in saved.names(""):
                saved.get_secret(name)
            # The session records are not in a backup, so their key stays the one of now.
            with suppress(SecretKeyError):
                if key := self._settings.get_secret(SESSIONS_KEY):
                    saved.update(secrets={SESSIONS_KEY: key})
        except SecretKeyError:
            raise RouterError(400, "The key file of this backup does not open its saved keys.") from None
        except (sqlite3.Error, ValueError):
            raise RouterError(400, "This backup is damaged.") from None


def apply_ready(data_dir: Path) -> None:
    """Before any store opens. A crash in the middle is safe: the next start does all of it again."""
    ready = data_dir / FOLDER / READY
    if not ready.is_dir():
        return
    names = {path.name for path in ready.iterdir() if restorable(path.name)}
    for journal in ("settings.db-wal", "settings.db-shm"):
        (data_dir / journal).unlink(missing_ok=True)
    for name in names:
        write_atomic(data_dir / name, (ready / name).read_bytes())
    for path in data_dir.iterdir():
        if path.is_file() and restorable(path.name) and path.name not in names:
            path.unlink()
    done = ready.with_name("part-restored")
    shutil.rmtree(done, ignore_errors=True)
    ready.rename(done)  # at once, so a half deleted folder is never applied
    shutil.rmtree(done, ignore_errors=True)
