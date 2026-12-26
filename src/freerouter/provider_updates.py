"""Versions and updates of the providers. This service has no access to Docker: tools/provider_updates.py on the server
does the work, and both leave files for each other in `updates/` of the data folder. Blocking calls."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from .atomic_file import write_atomic
from .providers import PROVIDER_IDS


def _parts(version: str) -> list[int]:
    return [int(part) for part in re.findall(r"\d+", version)]


class ProviderUpdates:
    def __init__(self, data_dir: Path) -> None:
        self._folder = Path(data_dir) / "updates"
        self._folder.mkdir(parents=True, exist_ok=True)  # the server's updater waits for it
        self._lock = threading.Lock()

    def _read(self, name: str) -> dict:
        try:
            return json.loads((self._folder / name).read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def _write(self, name: str, value: dict) -> None:
        write_atomic(self._folder / name, json.dumps(value).encode())

    def view(self) -> dict:
        """`ready` is false until the updater is set up on the server."""
        status = self._read("status.json")
        off, asked = self._read("auto.json").get("off", []), self._read("request.json").get("install", [])
        rows = []
        for provider in PROVIDER_IDS:
            row = status.get("providers", {}).get(provider, {})
            current, latest = row.get("current", ""), row.get("latest", "")
            rows.append({"id": provider, "current": current, "latest": latest,
                         "newer": bool(current and latest) and _parts(latest) > _parts(current),
                         "state": "waiting" if provider in asked else row.get("state", "idle"),
                         "failed": bool(latest) and row.get("refused") == latest, "note": row.get("note", ""),
                         "auto": provider not in off})
        return {"ready": bool(status), "checked": status.get("checked"), "providers": rows}

    def ask(self, *install: str) -> bool:
        """Checks every provider again, and updates the given ones. False when no updater is set up."""
        with self._lock:
            if not self._read("status.json"):
                return False
            waiting = self._read("request.json").get("install", [])
            self._write("request.json", {"install": sorted({*waiting, *install})})
            return True

    def set_auto(self, provider: str, on: bool) -> None:
        with self._lock:
            off = {*self._read("auto.json").get("off", [])} - {provider}
            self._write("auto.json", {"off": sorted(off if on else off | {provider})})

    def news(self) -> list[dict]:
        """Finished updates, for the bell."""
        return [{"kind": "provider_updated" if row["ok"] else "update_failed", "at": row["at"],
                 "provider": row["provider"], "from": row["from"], "to": row["to"]}
                for row in self._read("status.json").get("history", [])]
