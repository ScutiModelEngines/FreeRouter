"""Copies of the settings, keys and model choices in `backups/` of the data folder. Session records stay out."""
from __future__ import annotations

import asyncio
import logging
import re
import shutil
import sqlite3
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path

from .events import Events

FOLDER = "backups"
KEEP = 7  # of the daily ones, and of the others
CHECK = 3600.0  # seconds
MAX_FILE = 50_000_000
_NAME = re.compile(r"\d{4}-\d{2}-\d{2}(?:_\d{6}-(manual|restore))?", re.ASCII)
_JSON = re.compile(r"[\w.-]+\.json", re.ASCII)
_LEFT_OUT = ("admin_sessions.json",)

log = logging.getLogger("uvicorn.error")


def restorable(name: str) -> bool:
    """Whether a restore may write or delete this file of the data folder."""
    return name in ("settings.db", "secret.key") or (_JSON.fullmatch(name) is not None and name not in _LEFT_OUT)


class Backups:
    def __init__(self, data_dir: Path, events: Events) -> None:
        self._data = Path(data_dir)
        self.folder = self._data / FOLDER
        self._events = events
        self._lock = threading.Lock()
        self._told = ""  # the day a failure was last told
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def save(self, kind: str) -> None:
        """Blocking. A copy beside the daily one: `manual`, or `restore` for the state before a restore."""
        self.make(time.strftime(f"%Y-%m-%d_%H%M%S-{kind}", time.gmtime()))

    def make(self, name: str) -> None:
        """Blocking. Whole or not at all: the copy gets its name when it is complete."""
        with self._lock:
            if (self.folder / name).exists():
                return
            part = self.new_part()
            try:
                with (closing(sqlite3.connect(self._data / "settings.db", timeout=10)) as source,
                      closing(sqlite3.connect(part / "settings.db")) as copy):
                    source.backup(copy)
                for path in self._data.iterdir():
                    if (path.is_file() and not path.is_symlink() and path.name not in _LEFT_OUT
                            and ".db" not in path.name and path.suffix != ".tmp" and path.stat().st_size <= MAX_FILE):
                        shutil.copy2(path, part / path.name)
                part.rename(self.folder / name)
            finally:
                shutil.rmtree(part, ignore_errors=True)
            saved = self._saved()
            for old in [*[path for path in saved if "_" not in path.name][KEEP:],
                        *[path for path in saved if "_" in path.name][KEEP:]]:
                shutil.rmtree(old)

    def new_part(self) -> Path:
        self.folder.mkdir(mode=0o700, exist_ok=True)
        return Path(tempfile.mkdtemp(dir=self.folder, prefix="part-"))  # mode 0700

    def _saved(self) -> list[Path]:
        """Newest name first."""
        if not self.folder.is_dir():
            return []
        return sorted((path for path in self.folder.iterdir() if path.is_dir() and _NAME.fullmatch(path.name)),
                      reverse=True)

    def list(self) -> list[dict]:
        """Blocking. Newest first."""
        rows = [{"name": path.name, "kind": _NAME.fullmatch(path.name)[1] or "daily", "at": path.stat().st_mtime,
                 "size": sum(file.stat().st_size for file in path.iterdir())} for path in self._saved()]
        return sorted(rows, key=lambda row: row["at"], reverse=True)

    def delete(self, names: list[str]) -> None:
        """Blocking. Each one leaves the list whole, before its files go. One that is gone already is fine."""
        with self._lock:
            for name in names:
                if _NAME.fullmatch(name) and (self.folder / name).is_dir():
                    part = self.new_part()
                    (self.folder / name).rename(part / name)
                    shutil.rmtree(part)

    def files(self, name: str) -> dict[str, bytes] | None:
        """Blocking. The files of one backup that a restore takes."""
        if not _NAME.fullmatch(name) or not (self.folder / name).is_dir():
            return None
        return {path.name: path.read_bytes() for path in (self.folder / name).iterdir() if restorable(path.name)}

    async def _loop(self) -> None:
        while True:
            day = time.strftime("%Y-%m-%d", time.gmtime())
            try:
                await asyncio.to_thread(self.make, day)
            except Exception as error:
                log.error("The daily backup failed: %s", type(error).__name__)
                if self._told != day:
                    self._told = day
                    await asyncio.gather(asyncio.to_thread(self._events.add, "backup_failed"), return_exceptions=True)
            await asyncio.sleep(CHECK)
