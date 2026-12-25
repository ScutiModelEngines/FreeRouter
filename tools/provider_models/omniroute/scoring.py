"""Score each source from the test log."""
from collections import Counter
from datetime import datetime, timedelta, timezone

from .. import csv_file, source_scores
from . import files, server
from .names import CHAT_COMBOS


def usage(key: str) -> dict[str, int]:
    """Successful combo requests per source in the last 7 days. The model test does not use combos."""
    owners = {m["id"].split("/")[0]: m.get("owned_by") for m in server.call("GET", "/v1/models", key)["data"]}
    since = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    # shortcut: reads at most 10000 log rows and only what the server still keeps; use a stored
    # per-week total if combo traffic grows past that.
    logs = server.call("GET", "/api/usage/call-logs?combo=1&limit=10000", key)
    counts = Counter(r["provider"] for r in logs if r["status"] == 200 and r["timestamp"] >= since)
    return {alias: counts[owner] for alias, owner in owners.items()}


def score() -> None:
    # Only chat results judge a source; a log without the combo column is all chat.
    results = [r for r in csv_file.read(files.TEST_PATH) if r.get("combo", "light") in CHAT_COMBOS and r["status"] != "paid"]
    key = server.token()
    source_scores.rescore(files.SOURCES_PATH, results, lambda: usage(key))
