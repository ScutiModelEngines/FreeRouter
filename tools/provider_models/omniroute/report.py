"""Judge each model from its last requests, and reorder the chat combos by that."""
from datetime import datetime, timedelta, timezone

from .. import console, csv_file, reliability, tiers
from . import files, server
from .names import CHAT_COMBOS, PREFIX
from .push import CHAT_STRATEGY


def requests_by_model(key: str) -> dict[str, list]:
    """Catalog id -> (succeeded, seconds, output tokens) per request."""
    ids = {}  # (provider, model as the log writes it) -> catalog id
    for m in server.call("GET", "/v1/models", key)["data"]:
        ids[m.get("owned_by"), m["id"]] = ids[m.get("owned_by"), m["id"].partition("/")[2]] = m["id"]
    since = (datetime.now(timezone.utc) - timedelta(days=reliability.DAYS)).isoformat()
    # shortcut: reads at most 10000 log rows and only what the server still keeps; page with offset past that.
    logs = server.call("GET", "/api/usage/call-logs?combo=1&limit=10000", key)
    samples: dict[str, list] = {}
    unmatched = 0
    for r in logs:
        if r["status"] in (0, 499) or r["timestamp"] < since:  # still running, or the client gave up
            continue
        model = ids.get((r["provider"], r["model"]))
        if not model:
            unmatched += 1
            continue
        samples.setdefault(model, []).append(
            (200 <= r["status"] < 300, (r.get("duration") or 0) / 1000, (r.get("tokens") or {}).get("out") or 0))
    if unmatched:
        print(f"warning: {unmatched} requests name a model the server no longer lists")
    if len(logs) >= 10000:
        print("warning: more than 10000 log rows, only the newest were read")
    return samples


def judge_models(models: set[str], samples: dict[str, list]) -> dict[str, dict]:
    tests = {r["id"]: r for r in csv_file.read_optional(files.TEST_PATH)}
    rows = {}
    for model in models:
        score = tiers.intel(model.lower())[0]
        rows[model] = reliability.judge({"model": model, "tier": tiers.chat_combo(score) or "light", "score": score},
                                        samples.get(model, []), tests.get(model, {}))
    return rows


def report() -> None:
    key = server.token()
    samples = requests_by_model(key)
    combos = [c for c in server.all_combos(key)
              if c["name"].startswith(PREFIX) and c["name"].removeprefix(PREFIX) in CHAT_COMBOS]
    rows = judge_models({m for c in combos for m in server.members(c)} | samples.keys(), samples)
    reliability.publish(list(rows.values()), files.RELIABILITY_PATH)
    offer_order(key, combos, rows)


def offer_order(key: str, combos: list[dict], rows: dict[str, dict]) -> None:
    todo = []
    for c in combos:
        new = reliability.reorder(c.get("models", []), lambda m: rows.get(m if isinstance(m, str) else m["model"]))
        if new != c.get("models", []):
            print(f"{c['name']}: new top " + ", ".join(server.members({"models": new[:3]})))
            todo.append((c, new))
    if not todo:
        print("The combos are already in reliability order.")
        return
    if not console.confirm(f"Reorder {len(todo)} combo(s) by reliability?"):
        print("No combo changed.")
        return
    for c, new in todo:
        try:
            server.call("PUT", f"/api/combos/{c['id']}", key,
                        {"name": c["name"], "models": new, "strategy": c.get("strategy", CHAT_STRATEGY)})
            print(f"{c['name']}: done")
        except RuntimeError as error:
            print(f"{c['name']}: FAILED {error}")
