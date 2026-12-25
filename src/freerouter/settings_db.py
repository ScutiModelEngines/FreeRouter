"""Settings and secrets in SQLite in the data folder. Blocking calls: run off the event loop.

Secrets are encrypted with the key file beside the database. A missing or wrong key never
overwrites them: every read or write of a secret raises SecretKeyError instead.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
from collections.abc import Iterable, Iterator, Mapping
from contextlib import closing, contextmanager
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


class SecretKeyError(RuntimeError):
    """secret.key is missing, damaged or not the one the stored secrets were encrypted with."""


class SettingsDb:
    def __init__(self, data_dir: Path | str) -> None:
        data_dir = Path(data_dir)
        data_dir.mkdir(parents=True, exist_ok=True)
        self._path = data_dir / "settings.db"
        self._key_path = data_dir / "secret.key"
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS settings "
                       "(name TEXT PRIMARY KEY, value TEXT NOT NULL, secret INTEGER NOT NULL)")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """One connection per call, committed on success and rolled back on an error."""
        with closing(sqlite3.connect(self._path, timeout=10)) as db, db:
            yield db

    def get(self, name: str) -> str | None:
        """A plain setting; None when unset or when the name holds a secret."""
        with self._connect() as db:
            row = db.execute("SELECT value FROM settings WHERE name = ? AND NOT secret", (name,)).fetchone()
        return row[0] if row else None

    def has(self, name: str) -> bool:
        """Whether a value is saved, without decrypting it."""
        with self._connect() as db:
            return db.execute("SELECT 1 FROM settings WHERE name = ?", (name,)).fetchone() is not None

    def names(self, prefix: str) -> list[str]:
        """The saved names that start with `prefix`, secrets too, in order."""
        with self._connect() as db:
            rows = db.execute("SELECT name FROM settings WHERE substr(name, 1, ?) = ? ORDER BY name",
                              (len(prefix), prefix)).fetchall()
        return [row[0] for row in rows]

    def set(self, name: str, value: str) -> None:
        self.update({name: value})

    def delete(self, name: str) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM settings WHERE name = ?", (name,))

    def get_secret(self, name: str) -> str | None:
        with self._connect() as db:
            row = db.execute("SELECT value FROM settings WHERE name = ? AND secret", (name,)).fetchone()
            if row is None:
                return None
            cipher = self._cipher(db)
        try:
            return cipher.decrypt(row[0].encode()).decode()
        except InvalidToken:
            raise SecretKeyError(f"The stored secret {name!r} cannot be decrypted with secret.key.") from None

    def set_secret(self, name: str, value: str) -> None:
        self.update(secrets={name: value})

    def update(self, values: Mapping[str, str] | None = None,
               secrets: Mapping[str, str] | None = None, remove: Iterable[str] = ()) -> None:
        """Write and remove values in one transaction: all of it or none."""
        with self._connect() as db:
            # Holding the write lock also makes this the only process that may create the key.
            db.execute("BEGIN IMMEDIATE")
            rows = [(name, value, 0) for name, value in (values or {}).items()]
            if secrets:
                cipher = self._cipher(db)
                rows += [(name, cipher.encrypt(value.encode()).decode(), 1) for name, value in secrets.items()]
            db.executemany(
                "INSERT INTO settings (name, value, secret) VALUES (?, ?, ?) "
                "ON CONFLICT(name) DO UPDATE SET value = excluded.value, secret = excluded.secret",
                rows,
            )
            db.executemany("DELETE FROM settings WHERE name = ?", [(name,) for name in remove])

    def _cipher(self, db: sqlite3.Connection) -> Fernet:
        """The key, checked against a stored secret. Creates it only while no secret is stored."""
        stored = db.execute("SELECT value FROM settings WHERE secret LIMIT 1").fetchone()
        try:
            key = self._key_path.read_bytes()
        except FileNotFoundError:
            if stored:
                raise SecretKeyError(
                    f"{self._key_path} is missing but encrypted settings exist. Restore the key file.") from None
            key = self._create_key()
        try:
            cipher = Fernet(key)
            if stored:
                cipher.decrypt(stored[0].encode())
        except (ValueError, InvalidToken):
            raise SecretKeyError(
                f"{self._key_path} does not match the stored secrets. Restore the right key file.") from None
        return cipher

    def _create_key(self) -> bytes:
        """Write a complete file, then rename it, so no reader ever sees a partial key."""
        key = Fernet.generate_key()
        handle, temp = tempfile.mkstemp(dir=self._key_path.parent, prefix="secret.key.")  # mode 0600
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(key)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp, self._key_path)
        finally:
            Path(temp).unlink(missing_ok=True)
        return key
