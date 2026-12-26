"""Session records in sessions.db in the data folder. Blocking calls: run off the event loop.

Each system prompt, tool list and message is stored once, keyed by the hash of its content. Requests and answers are
encrypted; times, models, routes, errors, labels and notes are not.
"""
from __future__ import annotations

import json
import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..registry import RouteKey
from ..settings_db import SettingsDb
from . import query, stats
from .record import TurnRecord
from .seal import Seal

SEALED = 2  # user_version once every older record is encrypted
SEAL_BATCH = 50
LABELS_READ = 2000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, client_id TEXT NOT NULL, session_id TEXT NOT NULL,
    started_at REAL NOT NULL, last_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS sessions_key ON sessions (client_id, session_id);
CREATE INDEX IF NOT EXISTS sessions_age ON sessions (last_at, id);
CREATE TABLE IF NOT EXISTS turns (id TEXT PRIMARY KEY, session TEXT NOT NULL, at REAL NOT NULL,
    public_model TEXT NOT NULL, status INTEGER NOT NULL, error TEXT, attempts TEXT NOT NULL, reported_model TEXT,
    first_ms REAL, total_ms REAL NOT NULL, request BLOB, system BLOB, tools BLOB, messages BLOB, response BLOB,
    label TEXT, note TEXT);
CREATE INDEX IF NOT EXISTS turns_session ON turns (session);
CREATE INDEX IF NOT EXISTS turns_label ON turns (label, session) WHERE label IS NOT NULL;
CREATE TABLE IF NOT EXISTS blobs (hash BLOB PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS session_blobs (session TEXT NOT NULL, hash BLOB NOT NULL, PRIMARY KEY (session, hash))
    WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS session_blobs_hash ON session_blobs (hash);
CREATE TABLE IF NOT EXISTS session_routers (session TEXT NOT NULL, router TEXT NOT NULL,
    PRIMARY KEY (session, router)) WITHOUT ROWID;
"""


def _uncached(block: Any) -> Any:
    """A block without its cache marker, which moves between requests and would defeat storing it once."""
    if not isinstance(block, dict):
        return block
    block = {name: value for name, value in block.items() if name != "cache_control"}
    if block.get("type") == "tool_result" and isinstance(block.get("content"), list):
        block["content"] = [_uncached(item) for item in block["content"]]
    return block


def _message(message: Any) -> Any:
    if isinstance(message, dict) and isinstance(message.get("content"), list):
        return {**message, "content": [_uncached(block) for block in message["content"]]}
    return message


class SessionStore:
    def __init__(self, data_dir: Path | str, settings: SettingsDb) -> None:
        data_dir = Path(data_dir)
        data_dir.mkdir(parents=True, exist_ok=True)
        self._path = data_dir / "sessions.db"
        self._seal = Seal(settings)
        self._sealed_to = {"turns": 0, "blobs": 0}  # the last row looked at
        with self._connect() as db:
            db.execute("PRAGMA auto_vacuum=FULL")  # only takes effect before the first write
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(_SCHEMA + stats.SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self._path, timeout=10, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA secure_delete=ON")  # what is deleted or encrypted leaves no readable copy
            yield db

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        with self._connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def add(self, record: TurnRecord) -> None:
        """Save a turn as given: the caller masks it first."""
        if not record.kept:
            with self._write() as db:
                stats.add(db, secrets.token_hex(12), "", record.at, record.client_id, record.public_model, record.status,
                          record.error, json.dumps([asdict(item) for item in record.attempts]), record.first_ms,
                          record.total_ms, None)
            return
        with self._write() as db:
            row = None
            if record.session_id:
                row = db.execute("SELECT id FROM sessions WHERE client_id = ? AND session_id = ?",
                                 (record.client_id, record.session_id)).fetchone()
            session = row["id"] if row else secrets.token_hex(12)
            if row:
                db.execute("UPDATE sessions SET started_at = min(started_at, ?), last_at = max(last_at, ?) "
                           "WHERE id = ?", (record.at, record.at, session))
            else:
                db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?, ?)",
                           (session, record.client_id, record.session_id, record.at, record.at))
            request, system, tools, messages = self._parts(db, session, record.request)
            turn = secrets.token_hex(12)
            attempts = json.dumps([asdict(item) for item in record.attempts])
            db.execute(
                "INSERT INTO turns (id, session, at, public_model, status, error, attempts, reported_model, "
                "first_ms, total_ms, request, system, tools, messages, response) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (turn, session, record.at, record.public_model, record.status, record.error, attempts, record.reported_model,
                 record.first_ms, record.total_ms, request, system, tools, messages,
                 None if record.response is None else self._pack(record.response)))
            stats.add(db, turn, session, record.at, record.client_id, record.public_model, record.status,
                      record.error, attempts, record.first_ms, record.total_ms, record.response)
            db.executemany("INSERT OR IGNORE INTO session_routers VALUES (?, ?)",
                           [(session, item.router) for item in record.attempts])

    def _parts(self, db: sqlite3.Connection, session: str, request: dict | None) -> tuple:
        """The request split into (other fields, system hash, tools hash, message hashes)."""
        if request is None:
            return None, None, None, None
        rest = dict(request)

        def keep(value: Any) -> bytes:
            data = query.encode(value)
            digest = self._seal.digest(data)
            if db.execute("SELECT 1 FROM blobs WHERE hash = ?", (digest,)).fetchone() is None:
                db.execute("INSERT INTO blobs VALUES (?, ?)", (digest, self._seal.pack(data)))
            db.execute("INSERT OR IGNORE INTO session_blobs VALUES (?, ?)", (session, digest))
            return digest

        system = tools = messages = None
        if rest.get("system") is not None:
            value = rest.pop("system")
            system = keep([_uncached(block) for block in value] if isinstance(value, list) else value)
        if rest.get("tools") is not None:
            value = rest.pop("tools")
            tools = keep([_uncached(tool) for tool in value] if isinstance(value, list) else value)
        if isinstance(rest.get("messages"), list):
            messages = b"".join(keep(_message(item)) for item in rest.pop("messages"))
        return self._pack(rest), system, tools, messages

    def _pack(self, value: Any) -> bytes:
        return self._seal.pack(query.encode(value))

    def seal_old(self) -> bool:
        """Encrypt the next few records saved before the encryption. False when nothing is left."""
        with self._write() as db:
            if db.execute("PRAGMA user_version").fetchone()[0] >= SEALED:
                return False
            reached = dict(self._sealed_to)
            left = self._seal_rows(db, reached, "turns", ("request", "response")) or self._seal_rows(
                db, reached, "blobs", ("data",))
            if not left:
                db.execute(f"PRAGMA user_version = {SEALED}")
        self._sealed_to = reached  # only once the batch is saved
        if not left:
            self._release()
        return left

    def _seal_rows(self, db: sqlite3.Connection, reached: dict[str, int], table: str, columns: tuple[str, ...]) -> bool:
        rows = db.execute(f"SELECT rowid AS place, {', '.join(columns)} FROM {table} WHERE rowid > ? ORDER BY rowid LIMIT ?",
                          (reached[table], SEAL_BATCH)).fetchall()
        for row in rows:
            for name in columns:
                if self._seal.is_open(row[name]):
                    db.execute(f"UPDATE {table} SET {name} = ? WHERE rowid = ?", (self._seal.close(row[name]), row["place"]))
            reached[table] = row["place"]
        return bool(rows)

    def route_labels(self) -> list[tuple[RouteKey, str, float]]:
        """The labelled answers, newest first, each with the route that gave it."""
        with self._connect() as db:
            rows = db.execute("SELECT label, at, attempts FROM turns WHERE label IS NOT NULL ORDER BY at DESC LIMIT ?",
                              (LABELS_READ,)).fetchall()
        return [(RouteKey(item["router"], item["model_id"], item["upstream_id"]), row["label"], row["at"])
                for row in rows for item in json.loads(row["attempts"]) if item["outcome"] == "answered"]

    def size_bytes(self) -> int:
        """Bytes in use, without free pages and the write-ahead log."""
        with self._connect() as db:
            return self._size(db)

    @staticmethod
    def _size(db: sqlite3.Connection) -> int:
        pages, free, size = (db.execute(f"PRAGMA {name}").fetchone()[0]
                             for name in ("page_count", "freelist_count", "page_size"))
        return (pages - free) * size

    def prune(self, limit_bytes: int) -> None:
        """Delete the oldest unlabelled sessions, then the oldest labelled ones, until the limit holds."""
        removed = False
        while self.size_bytes() > limit_bytes:
            with self._write() as db:
                # Two queries: each walks the age index and stops early, so a big cleanup stays fast.
                row = db.execute(
                    "SELECT id FROM sessions s WHERE NOT EXISTS (SELECT 1 FROM turns t WHERE t.session = s.id "
                    "AND t.label IS NOT NULL) ORDER BY last_at, id LIMIT 1").fetchone()
                row = row or db.execute("SELECT id FROM sessions ORDER BY last_at, id LIMIT 1").fetchone()
                if row is None:
                    break
                self._delete(db, row["id"])
                removed = True
        if removed:
            self._release()

    def _release(self) -> None:
        """Give the freed disk space back."""
        with self._connect() as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()

    @staticmethod
    def _delete(db: sqlite3.Connection, session_id: str) -> bool:
        hashes = db.execute("SELECT hash FROM session_blobs WHERE session = ?", (session_id,)).fetchall()
        for table in ("turns", "turn_stats", "session_blobs", "session_routers"):
            db.execute(f"DELETE FROM {table} WHERE session = ?", (session_id,))
        db.executemany("DELETE FROM blobs WHERE hash = ?1 AND NOT EXISTS "
                       "(SELECT 1 FROM session_blobs WHERE hash = ?1)", [(row["hash"],) for row in hashes])
        return db.execute("DELETE FROM sessions WHERE id = ?", (session_id,)).rowcount > 0

    def delete(self, id: str) -> bool:
        with self._write() as db:
            found = self._delete(db, id)
        if found:
            self._release()
        return found

    def label(self, turn_id: str, label: str | None, note: str | None) -> bool:
        if label is not None and label not in query.LABELS:
            raise ValueError("Unknown label.")
        with self._write() as db:
            return db.execute("UPDATE turns SET label = ?, note = ? WHERE id = ?",
                              (label, None if label is None else note, turn_id)).rowcount > 0

    def fill_stats(self, after: int = 0) -> int | None:
        """Count the next few turns saved before their numbers were kept. None when nothing is left."""
        with self._write() as db:
            return stats.fill(db, self._seal, after)

    def stats_filled(self) -> bool:
        with self._connect() as db:
            return stats.filled(db)

    def first_turn_at(self) -> float | None:
        with self._connect() as db:
            return stats.first_at(db)

    def turn_stats(self, start: float) -> Iterator[sqlite3.Row]:
        """The numbers of every turn since `start`. Read it in one thread."""
        with self._connect() as db:
            yield from stats.since(db, start)

    def list(self, cursor: str | None = None, label: str | None = None, provider: str | None = None,
             limit: int = 50) -> dict:
        with self._connect() as db:
            return query.list_sessions(db, cursor, label, provider, limit)

    def get(self, id: str) -> dict | None:
        with self._connect() as db:
            db.execute("BEGIN")  # one snapshot, so a prune cannot take blobs mid-read
            return query.get_session(db, self._seal, id)

    def export(self, labelled_only: bool) -> Iterator[str]:
        """JSON lines, one per turn. No connection stays open between lines, so any thread may pull them."""
        with self._connect() as db:
            where = " WHERE label IS NOT NULL" if labelled_only else ""
            ids = [row["id"] for row in db.execute("SELECT id FROM turns" + where + " ORDER BY rowid")]
        for turn_id in ids:
            with self._connect() as db:
                db.execute("BEGIN")
                line = query.export_turn(db, self._seal, turn_id)
            if line is not None:  # deleted or pruned meanwhile
                yield line
