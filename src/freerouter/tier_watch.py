"""Tells when a tier has one working route left, or none, and when it has enough again."""
from __future__ import annotations

import json
from collections import deque

from .events import Events
from .registry import TIERS
from .settings_db import SettingsDb

ENOUGH = 2  # working routes
STEADY = 3  # checks in a row that must agree, because routes rest for a few minutes all the time
_LOW = "notifications.low_tiers"  # JSON: tier to the routes it had when the bell last told


class TierWatch:
    def __init__(self, settings: SettingsDb, events: Events) -> None:
        self._settings = settings
        self._events = events
        self._seen = {tier: deque(maxlen=STEADY) for tier in TIERS}

    def check(self, rows: list[dict]) -> None:
        """`rows`: every route, as the registry lists them. Blocking: run off the event loop."""
        told = json.loads(self._settings.get(_LOW) or "{}")
        now = dict(told)
        for tier, seen in self._seen.items():
            seen.append(sum(row["smart_eligible"] and row["tier"] == tier for row in rows))
            if len(seen) < STEADY:
                continue
            left = max(seen)
            if left < ENOUGH:
                now[tier] = left
                if left < told.get(tier, ENOUGH):
                    self._events.add("tier_low", tier=tier, left=left)
            elif tier in told and min(seen) >= ENOUGH:
                del now[tier]
                self._events.add("tier_ok", tier=tier, left=min(seen))
        if now != told:
            self._settings.set(_LOW, json.dumps(now))
