"""Finished benchmark runs in benchmarks.db in the data folder. Blocking calls: run off the event loop."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

MAX_SAVED_RUNS = 100


def summary(snapshot: dict) -> dict:
    """One history row: the run without its results. A limited or requeued attempt does not count as tested."""
    settled = [row for row in snapshot["results"] if not row["rate_limited"] and not row["requeued"]]
    passed = sum(row["passed"] for row in settled)
    fields = ("id", "state", "started_at", "finished_at", "attempted", "planned_routes")
    return {**{name: snapshot[name] for name in fields},
            "paused_s": snapshot.get("paused_s", 0.0), "can_continue": snapshot.get("can_continue", False),
            "tested": len(settled), "passed": passed, "failed": len(settled) - passed}


class BenchmarkLog:
    def __init__(self, data_dir: Path | str) -> None:
        self._path = Path(data_dir) / "benchmarks.db"
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, started_at REAL NOT NULL, "
                       "summary TEXT NOT NULL, snapshot TEXT NOT NULL)")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """One connection per call, committed on success and rolled back on an error."""
        with closing(sqlite3.connect(self._path, timeout=10)) as db, db:
            yield db

    def save(self, snapshot: dict) -> None:
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO runs VALUES (?, ?, ?, ?)",
                       (snapshot["id"], snapshot["started_at"], json.dumps(summary(snapshot)), json.dumps(snapshot)))
            db.execute("DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY started_at DESC LIMIT ?)",
                       (MAX_SAVED_RUNS,))

    def list(self) -> list[dict]:
        """Newest first."""
        # Summaries saved before `can_continue` was added have it only in the snapshot.
        with self._connect() as db:
            rows = db.execute("SELECT summary, COALESCE(json_extract(summary, '$.can_continue'), "
                              "json_extract(snapshot, '$.can_continue'), 0) FROM runs ORDER BY started_at DESC")
            return [{**json.loads(row[0]), "can_continue": bool(row[1])} for row in rows]

    def get(self, run_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT snapshot FROM runs WHERE id = ?", (run_id,)).fetchone()
        return json.loads(row[0]) if row else None
