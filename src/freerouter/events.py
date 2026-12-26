"""Things the bell should tell that no other store keeps. Blocking calls: run off the event loop."""
from __future__ import annotations

import json
import threading
import time

from .settings_db import SettingsDb

_EVENTS = "notifications.events"  # JSON, newest first
MOST = 50


class Events:
    def __init__(self, settings: SettingsDb) -> None:
        self._settings = settings
        self._lock = threading.Lock()

    def add(self, kind: str, **facts: object) -> None:
        with self._lock:
            self._settings.set(_EVENTS, json.dumps([{"kind": kind, "at": time.time(), **facts}, *self.list()][:MOST]))

    def list(self) -> list[dict]:
        return json.loads(self._settings.get(_EVENTS) or "[]")
