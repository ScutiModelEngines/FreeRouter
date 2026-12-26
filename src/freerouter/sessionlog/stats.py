"""The numbers of each turn in a small table of their own, so counting never reads the large request and answer."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Any

from .seal import Seal

SCHEMA = """
CREATE TABLE IF NOT EXISTS turn_stats (turn TEXT PRIMARY KEY, session TEXT NOT NULL, at REAL NOT NULL,
    client TEXT NOT NULL, model TEXT NOT NULL, status INTEGER NOT NULL, failed INTEGER NOT NULL, attempts TEXT NOT NULL,
    first_ms REAL, total_ms REAL NOT NULL, input INTEGER, output INTEGER, cached INTEGER);
CREATE INDEX IF NOT EXISTS turn_stats_at ON turn_stats (at);
CREATE INDEX IF NOT EXISTS turn_stats_session ON turn_stats (session);
"""
FILLED = 1  # user_version once every older turn is counted
BATCH = 100


def tokens(response: Any) -> tuple[int | None, int | None, int | None]:
    """Input, output and cached tokens. A provider that reports none leaves zeros, which means unknown."""
    usage = response.get("usage") if isinstance(response, dict) else None
    if not isinstance(usage, dict):
        return None, None, None
    counts = [usage.get(name) for name in ("input_tokens", "output_tokens", "cache_read_input_tokens")]
    counts = [value if type(value) is int and value > 0 else 0 for value in counts]
    return tuple(counts) if any(counts) else (None, None, None)


def add(db: sqlite3.Connection, turn: str, session: str, at: float, client: str, model: str, status: int,
        error: str | None, attempts: str, first_ms: float | None, total_ms: float, response: Any) -> None:
    db.execute("INSERT OR IGNORE INTO turn_stats VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (turn, session, at, client, model, status, error is not None or status >= 400, attempts, first_ms,
                total_ms, *tokens(response)))


def filled(db: sqlite3.Connection) -> bool:
    return db.execute("PRAGMA user_version").fetchone()[0] >= FILLED


def fill(db: sqlite3.Connection, seal: Seal, after: int) -> int | None:
    """Count one batch of turns saved before this table existed. Gives where to go on, None at the end."""
    if filled(db):
        return None
    rows = db.execute("SELECT t.rowid AS place, t.*, s.client_id FROM turns t JOIN sessions s ON s.id = t.session "
                      "WHERE t.rowid > ? ORDER BY t.rowid LIMIT ?", (after, BATCH)).fetchall()
    for row in rows:
        add(db, row["id"], row["session"], row["at"], row["client_id"], row["public_model"], row["status"],
            row["error"], row["attempts"], row["first_ms"], row["total_ms"], seal.unpack(row["response"]))
    if rows:
        return rows[-1]["place"]
    db.execute(f"PRAGMA user_version = {FILLED}")
    return None


def first_at(db: sqlite3.Connection) -> float | None:
    return db.execute("SELECT min(at) FROM turn_stats").fetchone()[0]


def since(db: sqlite3.Connection, start: float) -> Iterator[sqlite3.Row]:
    return db.execute("SELECT * FROM turn_stats WHERE at >= ?", (start,))
