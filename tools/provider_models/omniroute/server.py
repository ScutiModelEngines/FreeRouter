"""OmniRoute's management API."""
import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.request
from functools import cache

from .. import dotenv
from .files import ROOT

URL = os.environ.get("OMNIROUTE_URL", "http://scutiserver1.local:29651").rstrip("/")


@cache
def token() -> str:
    key = dotenv.value(ROOT / ".env", "OMNIROUTE_MANAGE_KEY").strip()
    if key:
        return key
    if not sys.stdin.isatty():
        raise SystemExit(f"Set OMNIROUTE_MANAGE_KEY in {ROOT / '.env'} or the environment, or run in a terminal to enter the OmniRoute API key.")
    key = getpass.getpass("OmniRoute API key (manage scope): ").strip()
    if not key:
        raise SystemExit("OmniRoute API key is required.")
    return key


def call(method: str, path: str, key: str, body: dict | None = None):
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(URL + path, data, headers, method=method)
    for attempt in range(6):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            # 503 catalog_build_timeout: the server is still building its model list, so wait and retry.
            if error.code == 503 and method == "GET" and attempt < 5:
                time.sleep(10)
                continue
            raise RuntimeError(f"{method} {path}: {error.code} {error.read().decode()[:300]}") from None


def all_combos(key: str) -> list[dict]:
    """Every saved combo; the API caps a page at 200."""
    found: list[dict] = []
    while True:
        page = call("GET", f"/api/combos?limit=200&offset={len(found)}", key)
        found += page.get("combos", [])
        if not page.get("combos") or len(found) >= page.get("total", 0):
            return found


def members(combo: dict) -> list[str]:
    return [m if isinstance(m, str) else m["model"] for m in combo.get("models", [])]
