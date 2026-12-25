"""Score each source, a platform or a custom provider by its key label, from the test log."""
from datetime import datetime, timedelta, timezone

from .. import csv_file, source_scores, sources
from . import files, server
from .models import request_name, source_of


def usage(token: str) -> dict[str, int]:
    """Successful requests per source in the last 7 days. Our tests send with Python-urllib, so they are left out."""
    since = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    # shortcut: reads the newest 5000 requests only; page through them if traffic grows past that.
    rows = server.call("GET", "/api/analytics/requests?limit=5000", token)["rows"]
    counts: dict[str, int] = {}
    for r in rows:
        if r["status"] == "success" and r["createdAt"] >= since and not r["clientUserAgent"].startswith("Python-urllib"):
            name = r["keyLabel"] if r["platform"] == "custom" else r["platform"]
            counts[name] = counts.get(name, 0) + 1
    return counts


def score() -> None:
    results = csv_file.read(files.TEST_PATH)
    token = server.login()
    owner = {request_name(m): source_of(m) for m in server.call("GET", "/api/models", token)}
    off_before = sources.disabled(csv_file.read_optional(files.SOURCES_PATH))
    # A model removed since the test says nothing. A switched-off model that failed its retry is old news,
    # unless its whole source is disabled and this is the source's recheck.
    results = [r for r in results if r["id"] in owner
               and (r["status"] == "ok" or not r.get("retried") or owner[r["id"]] in off_before)]
    source_scores.rescore(files.SOURCES_PATH, results, lambda: usage(token), of=lambda r: owner[r["id"]])
