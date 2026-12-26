"""The bell's list, read from the saved provider checks, benchmark runs, events and updates. Blocking calls: run off the event loop."""
from __future__ import annotations

from collections.abc import Iterable

from .benchmark.log import BenchmarkLog
from .events import Events
from .provider_checks.history import DOWN_AFTER, MAX_GAP, ProviderHistory
from .provider_updates import ProviderUpdates
from .settings_db import SettingsDb

WINDOW = 7 * 24 * 3600.0  # seconds
MOST = 50
READ, CLEARED = "notifications.read_at", "notifications.cleared_at"


def outages(checks: Iterable[tuple[float, bool]], start: float) -> list[dict]:
    """One provider's checks since `start`, oldest first: when it counted as down, and when it answered again."""
    found, since, last, told, known = [], None, None, False, True
    for at, healthy in checks:
        if last is None:
            known = at - start > MAX_GAP  # else it may have failed since before the window
        elif at - last > MAX_GAP:
            since, told, known = None, False, True
        last = at
        if healthy:
            if told:
                found.append({"kind": "provider_up", "at": at, "since": since})
            since, told, known = None, False, True
            continue
        since = at if since is None else since
        if known and not told and at - since >= DOWN_AFTER:
            told = True
            found.append({"kind": "provider_down", "at": at, "since": since})
    return found


class Notifications:
    def __init__(self, checks: ProviderHistory, runs: BenchmarkLog, settings: SettingsDb,
                 events: Events, updates: ProviderUpdates) -> None:
        self._checks = checks
        self._runs = runs
        self._settings = settings
        self._events = events
        self._updates = updates

    def list(self, now: float) -> dict:
        """Newest first."""
        start = now - WINDOW
        after = max(start, self._time(CLEARED))
        items = [{**item, "provider": provider} for provider, checks in self._checks.since(start).items()
                 for item in outages(checks, start)]
        # A cancelled run was stopped by the user, who knows.
        items += [{"kind": f"benchmark_{run['state']}", "at": run["finished_at"], "run": run["id"],
                   "passed": run["passed"], "tested": run["tested"]}
                  for run in self._runs.list() if run["state"] in ("completed", "failed")]
        items += self._events.list() + self._updates.news()
        read = self._time(READ)
        items = sorted((item for item in items if item["at"] > after), key=lambda item: item["at"], reverse=True)[:MOST]
        return {"notifications": [{**item, "unread": item["at"] > read} for item in items]}

    def mark(self, at: float, clear: bool) -> None:
        """Everything up to `at` was seen, or is removed from the list."""
        names = (READ, CLEARED) if clear else (READ,)
        self._settings.update({name: repr(max(at, self._time(name))) for name in names})

    def _time(self, name: str) -> float:
        return float(self._settings.get(name) or 0)
