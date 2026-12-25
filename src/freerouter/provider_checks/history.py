"""Regular checks of each provider in provider_health.db in the data folder. Blocking calls: run off the event loop."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path

KEEP = 400 * 24 * 3600.0  # seconds
DOWN_AFTER = 900.0  # seconds of failed checks before the UI warns
MAX_GAP = 3600.0  # after a longer time without checks, what came before says nothing about now


class ProviderHistory:
    def __init__(self, data_dir: Path | str) -> None:
        self._path = Path(data_dir) / "provider_health.db"
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS checks (at REAL NOT NULL, provider TEXT NOT NULL, "
                       "healthy INTEGER NOT NULL, cooled INTEGER, PRIMARY KEY (at, provider)) WITHOUT ROWID")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """One connection per call, committed on success and rolled back on an error."""
        with closing(sqlite3.connect(self._path, timeout=10)) as db, db:
            yield db

    def add(self, at: float, checks: Iterable[tuple[str, bool, int | None]]) -> None:
        """`checks`: provider, healthy, and its routes in cooldown or None when its routes are unknown."""
        with self._connect() as db:
            db.executemany("INSERT OR REPLACE INTO checks VALUES (?, ?, ?, ?)", [(at, *check) for check in checks])
            db.execute("DELETE FROM checks WHERE at < ?", (at - KEEP,))

    def down_since(self, provider: str, now: float) -> float | None:
        """When the checks of a provider began to fail, if the latest one failed."""
        first, later = None, now
        with self._connect() as db:
            for at, healthy in db.execute("SELECT at, healthy FROM checks WHERE provider = ? ORDER BY at DESC",
                                          (provider,)):
                if healthy or later - at > MAX_GAP:
                    break
                first = later = at
        return first

    def since(self, start: float) -> dict[str, list[tuple[float, bool]]]:
        """Each provider's checks from `start` on, oldest first."""
        found: dict[str, list[tuple[float, bool]]] = {}
        with self._connect() as db:
            for provider, at, healthy in db.execute(
                    "SELECT provider, at, healthy FROM checks WHERE at >= ? ORDER BY at", (start,)):
                found.setdefault(provider, []).append((at, bool(healthy)))
        return found

    def series(self, start: float, size: float, buckets: int) -> dict:
        """For each provider and bucket: checks made, checks passed, and the average of its routes in cooldown."""
        found: dict[str, dict] = {}
        with self._connect() as db:
            since = db.execute("SELECT min(at) FROM checks").fetchone()[0]
            rows = db.execute(
                "SELECT provider, min(CAST((at - ?1) / ?2 AS INTEGER), ?3 - 1) AS bucket, count(*), sum(healthy), "
                "avg(cooled) FROM checks WHERE at >= ?1 GROUP BY provider, bucket", (start, size, buckets))
            for provider, bucket, checked, healthy, cooled in rows:
                item = found.setdefault(provider, {"name": provider, "checked": [0] * buckets,
                                                   "healthy": [0] * buckets, "cooled": [None] * buckets})
                item["checked"][bucket], item["healthy"][bucket], item["cooled"][bucket] = checked, healthy, cooled
        return {"since": since, "providers": list(found.values())}
