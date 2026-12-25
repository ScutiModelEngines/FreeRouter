"""Judge each model from its last requests, and reorder the chains by that."""
from datetime import datetime, timedelta, timezone

from .. import console, csv_file, reliability, tiers
from . import files, server
from .chains import COMBOS, propose
from .models import request_name


def request_log(token: str) -> list[dict]:
    """The last reliability.DAYS days of requests, without our own model tests. The server caps a page at 500."""
    since = (datetime.now(timezone.utc) - timedelta(days=reliability.DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found: dict[int, dict] = {}  # by id: new requests shift the pages while we read
    offset = 0
    while True:
        rows = server.call("GET", f"/api/analytics/requests?limit=500&offset={offset}", token)["rows"]
        found.update((r["id"], r) for r in rows if r["createdAt"] >= since)
        offset += len(rows)
        if not rows or rows[-1]["createdAt"] < since:
            return [r for r in found.values() if not (r["clientUserAgent"] or "").startswith("Python-urllib")]


def model_key(platform: str, model_id: str, label: str) -> tuple:
    return platform, model_id, label if platform == "custom" else ""


def judge_models(models: list[dict], requests: list[dict]) -> dict[int, dict]:
    samples: dict[tuple, list] = {}
    for r in requests:
        if r["requestType"] == "chat" and r["status"] != "canceled":
            samples.setdefault(model_key(r["platform"], r["modelId"], r["keyLabel"]), []).append(
                (r["status"] == "success", (r["latencyMs"] or 0) / 1000, r["outputTokens"] or 0))
    tests = {r["id"]: r for r in csv_file.read_optional(files.TEST_PATH)}
    rows = {}
    for m in models:
        score = propose(m)["score"]
        tier, key = tiers.chat_combo(score), model_key(m["platform"], m["modelId"], m.get("keyLabel", ""))
        if tier and (m["enabled"] or key in samples):
            rows[m["id"]] = reliability.judge({"model": f"{m['platform']}/{m['modelId']}", "tier": tier, "score": score},
                                              samples.get(key, []), tests.get(request_name(m), {}))
    return rows


def report() -> None:
    token = server.login()
    models = server.call("GET", "/api/models", token)
    rows = judge_models(models, request_log(token))
    reliability.publish(list(rows.values()), files.RELIABILITY_PATH)
    offer_order(token, rows)


def offer_order(token: str, rows: dict[int, dict]) -> None:
    todo = []
    for profile in server.call("GET", "/api/profiles", token):
        name = profile["name"].lower()
        if name not in COMBOS:
            continue
        now = server.call("GET", f"/api/profiles/{profile['id']}/models", token)
        new = reliability.reorder(now, lambda e: rows.get(e["model_db_id"]))
        if new != now:
            print(f"{name}: new top " + ", ".join(e["model_id"] for e in new[:3]))
            todo.append((name, profile["id"], new))
    if not todo:
        print("The chains are already in reliability order.")
        return
    if not console.confirm(f"Reorder {len(todo)} chain(s) by reliability?"):
        print("No chain changed.")
        return
    for name, profile_id, new in todo:
        body = [{"modelDbId": e["model_db_id"], "priority": n, "enabled": e["enabled"]} for n, e in enumerate(new, 1)]
        try:
            server.call("PUT", f"/api/profiles/{profile_id}/reorder", token, body)
            print(f"{name}: done")
        except RuntimeError as error:
            print(f"{name}: FAILED {error}")
