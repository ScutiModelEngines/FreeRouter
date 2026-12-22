"""Short-lived, one-time previews that a later call confirms."""
from __future__ import annotations

import secrets
import time

from .errors import RouterError

PREVIEW_TTL = 120.0
MAX_PREVIEWS = 16


class Previews:
    def __init__(self) -> None:
        self._previews: dict[str, dict] = {}

    def _drop_expired(self) -> None:
        now = time.time()
        self._previews = {key: value for key, value in self._previews.items() if value["expires"] > now}

    def store(self, kind: str, payload: dict) -> str:
        self._drop_expired()
        while len(self._previews) >= MAX_PREVIEWS:
            self._previews.pop(next(iter(self._previews)))
        preview_id = secrets.token_urlsafe(16)
        self._previews[preview_id] = {**payload, "kind": kind, "expires": time.time() + PREVIEW_TTL}
        return preview_id

    def take(self, preview_id: object, kind: str) -> dict:
        if not isinstance(preview_id, str) or not preview_id:
            raise RouterError(400, "preview_id is required.")
        self._drop_expired()
        preview = self._previews.get(preview_id)
        if preview is None:
            raise RouterError(400, "The preview is expired or unknown.")
        if preview["kind"] != kind:
            raise RouterError(400, f"The preview is not a {kind} preview.")
        return self._previews.pop(preview_id)
