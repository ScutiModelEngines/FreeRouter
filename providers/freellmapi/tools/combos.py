"""Build the chat fallback chains from the model list: `pull`, edit the `combo` column, `push`.

pull    writes every model to .analysis/_models.csv with a score and a proposed chain.
push    sends stat edits from the CSV, then makes each chain hold exactly the models of its `combo` rows.
        When a test log exists, only models that answered and are not paid are kept, and the ones that did
        not call the test tool go to `chats`. Smartest first, then fastest.
weekly  add the providers' new models, pull, ask whether to retest disabled models and sources, test (switched-off models that are not paid get a retry when yes), then ask to enable or disable models and push the chains, then ask to score the sources.
        pull rewrites the CSV, so hand edits are lost.
report  judges each model from its last 7 days of requests (reliability.py), writes .analysis/_models_reliability.csv, then
        asks whether to reorder the chains by it. No model is added or removed; the next push or weekly run sorts again.
check   runs the offline self-check.

The order only matters for a chain whose strategy is Manual order; new chains are made that way and
existing chains keep theirs. Login and server are the same as model_stats.py.
"""
import csv
import sys
from datetime import datetime, timedelta, timezone

import health
import model_stats
import reliability
import sources
import tiers

COMBOS = ["light", "standard", "heavy", "extreme", "chats"]  # chats: models that do not call tools


def chat_combo(score: int) -> str:
    """Tier by the 0-100 score, the same limits as OmniRouteService; guard and tiny models get none."""
    if score < 30:
        return ""
    return "extreme" if score >= 90 else "heavy" if score >= 78 else "standard" if score >= 55 else "light"


def propose(model: dict) -> dict:
    score = tiers.intel(model["modelId"].lower())[0]
    return {"score": score, "combo": chat_combo(score)}


def pull() -> None:
    model_stats.pull(propose, ["score", "combo"])


def select(rows: list[dict], models: dict[str, dict], results: list[dict], off: set[str] = frozenset(),
           current: dict[str, set[int]] = {}) -> dict[str, list[int]]:
    """Chain name -> model ids, best first. `models` is the live list by id; switched-off models are left out.

    A model already in a chain (`current`) stays unless it is dead or paid: a rate limit or timeout can pass.
    """
    tested = {r["id"]: r for r in results}
    has_tool_data = any(r.get("tools") for r in results)
    members = set().union(*current.values())
    groups: dict[str, list[tuple]] = {}
    for row in rows:
        combo, model = row["combo"].strip().lower(), models.get(row["id"])
        if not combo or model is None or not model["enabled"]:
            continue
        if combo not in COMBOS:
            raise ValueError(f"unknown combo {combo!r} for {row['modelId']}; use one of {COMBOS}")
        seconds = 0.0
        if results:
            result = tested.get(health.request_name(model)) or {}
            if result.get("free") == "no" or result.get("status") in health.OFF or health.source_of(model) in off:
                continue
            if result.get("status") != "ok":  # no answer this time
                if int(row["id"]) not in members:
                    continue
                if int(row["id"]) in current.get("chats", set()):
                    combo = "chats"
                seconds = float("inf")
            elif result.get("tools") == "no":
                combo = "chats"
            elif combo != "chats" and has_tool_data and result.get("tools") != "yes":
                continue
            else:
                seconds = float(result["seconds"])
        groups.setdefault(combo, []).append((-int(row["score"]), seconds, int(row["id"])))
    return {name: [model_id for *_, model_id in sorted(groups[name])] for name in COMBOS if name in groups}


def body_for(ids: list[int]) -> list[dict]:
    """Body for PUT /api/profiles/{id}/reorder, which replaces that chain's rows."""
    return [{"modelDbId": i, "priority": n, "enabled": True} for n, i in enumerate(ids, 1)]


def push() -> None:
    model_stats.push()  # first, so a model switched on in the CSV can join a chain
    push_chains()


def push_chains(ask: bool = True) -> None:
    with model_stats.CSV_PATH.open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    if rows and "combo" not in rows[0]:
        raise ValueError(".analysis/_models.csv has no combo column; run pull first")
    results = []
    if health.TEST_PATH.exists():
        with health.TEST_PATH.open(newline="", encoding="utf-8-sig") as file:
            results = list(csv.DictReader(file))
    else:
        print("no test log, building the chains from the CSV unfiltered")
    token = model_stats.login()
    models = {str(m["id"]): m for m in model_stats.call("GET", "/api/models", token)}
    existing = {p["name"].lower(): p for p in model_stats.call("GET", "/api/profiles", token)}
    saved = {name: [m["model_db_id"] for m in model_stats.call("GET", f"/api/profiles/{existing[name]['id']}/models", token)
                    if m["enabled"]] for name in COMBOS if name in existing}  # in priority order
    groups = select(rows, models, results, sources.disabled(health.source_state()),
                    {name: set(ids) for name, ids in saved.items()})
    todo = []
    for name in COMBOS:
        if name not in groups:
            print(f"warning: no working model for {name}; the server keeps its old list")
            continue
        profile, ids, now = existing.get(name), groups[name], saved.get(name, [])
        if ids == now:
            continue
        print(f"{name}: {'update' if profile else 'create'}, {len(ids)} models "
              f"(+{len(set(ids) - set(now))} -{len(set(now) - set(ids))})")
        todo.append((name, profile, body_for(ids)))
    if not todo or ask and not confirm(f"Apply {len(todo)} chain(s)?"):
        print("No chain changed.")
        return
    for name, profile, body in todo:
        try:
            if not profile:
                profile = model_stats.call("POST", "/api/profiles", token, {"name": name, "empty": True})
                model_stats.call("PUT", f"/api/profiles/{profile['id']}", token, {"routing_strategy": "priority"})
            # Not PUT /api/fallback?profile=: older servers ignore the parameter there and write to the active chain.
            model_stats.call("PUT", f"/api/profiles/{profile['id']}/reorder", token, body)
            saved = model_stats.call("GET", f"/api/profiles/{profile['id']}/models", token)
            if [m["model_db_id"] for m in saved if m["enabled"]] != [r["modelDbId"] for r in body]:
                raise RuntimeError("the server did not keep the pushed list")
            print(f"{name}: done")
        except RuntimeError as error:
            print(f"{name}: FAILED {error}")


def confirm(question: str) -> bool:
    return input(f"{question} [y/N] ").strip().lower() == "y"


def weekly() -> None:
    health.refresh()
    pull()
    health.test(then_score=False, retest=confirm("Retest disabled models and sources?"))
    if confirm("Apply the results (enable or disable models, then push the chains)?"):
        health.apply(ask=False)
        pull()  # so the CSV shows the new on/off state
        push_chains(ask=False)
    if confirm("Score the sources from this test?"):
        health.score()


def request_log(token: str) -> list[dict]:
    """The last reliability.DAYS days of requests, without our own model tests. The server caps a page at 500."""
    since = (datetime.now(timezone.utc) - timedelta(days=reliability.DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found: dict[int, dict] = {}  # by id: new requests shift the pages while we read
    offset = 0
    while True:
        rows = model_stats.call("GET", f"/api/analytics/requests?limit=500&offset={offset}", token)["rows"]
        found.update((r["id"], r) for r in rows if r["createdAt"] >= since)
        offset += len(rows)
        if not rows or rows[-1]["createdAt"] < since:
            return [r for r in found.values() if not (r["clientUserAgent"] or "").startswith("Python-urllib")]


def model_key(platform: str, model_id: str, label: str) -> tuple:
    return platform, model_id, label if platform == "custom" else ""


def report() -> None:
    token = model_stats.login()
    models = model_stats.call("GET", "/api/models", token)
    samples: dict[tuple, list] = {}
    for r in request_log(token):
        if r["requestType"] == "chat" and r["status"] != "canceled":
            samples.setdefault(model_key(r["platform"], r["modelId"], r["keyLabel"]), []).append(
                (r["status"] == "success", (r["latencyMs"] or 0) / 1000, r["outputTokens"] or 0))
    tests = {}
    if health.TEST_PATH.exists():
        with health.TEST_PATH.open(newline="", encoding="utf-8-sig") as file:
            tests = {r["id"]: r for r in csv.DictReader(file)}
    rows = {}
    for m in models:
        score = propose(m)["score"]
        tier, key = chat_combo(score), model_key(m["platform"], m["modelId"], m.get("keyLabel", ""))
        if tier and (m["enabled"] or key in samples):
            name = health.request_name(m)
            rows[m["id"]] = reliability.judge({"model": f"{m['platform']}/{m['modelId']}", "tier": tier, "score": score},
                                              samples.get(key, []), tests.get(name, {}))
    model_stats.ANALYSIS.mkdir(parents=True, exist_ok=True)
    reliability.publish(list(rows.values()), model_stats.ANALYSIS / "_models_reliability.csv")

    todo = []
    for profile in model_stats.call("GET", "/api/profiles", token):
        name = profile["name"].lower()
        if name not in COMBOS:
            continue
        now = model_stats.call("GET", f"/api/profiles/{profile['id']}/models", token)
        new = reliability.reorder(now, lambda e: rows.get(e["model_db_id"]))
        if new != now:
            print(f"{name}: new top " + ", ".join(e["model_id"] for e in new[:3]))
            todo.append((name, profile["id"], new))
    if not todo:
        print("The chains are already in reliability order.")
        return
    if not confirm(f"Reorder {len(todo)} chain(s) by reliability?"):
        print("No chain changed.")
        return
    for name, profile_id, new in todo:
        body = [{"modelDbId": e["model_db_id"], "priority": n, "enabled": e["enabled"]} for n, e in enumerate(new, 1)]
        try:
            model_stats.call("PUT", f"/api/profiles/{profile_id}/reorder", token, body)
            print(f"{name}: done")
        except RuntimeError as error:
            print(f"{name}: FAILED {error}")


def check() -> None:
    reliability.check()
    models = {str(i): {"id": i, "modelId": m, "enabled": m != "off", "platform": "p", "keyLabel": ""}
              for i, m in enumerate(["slow", "fast", "talker", "dead", "off", "paid"], 1)}
    rows = [{"id": i, "modelId": m["modelId"], "combo": "heavy", "score": "80"} for i, m in models.items()]
    log = [{"id": i, "status": s, "tools": t, "seconds": n, "free": f} for i, s, t, n, f in
           [("slow", "ok", "yes", "9", "yes"), ("fast", "ok", "yes", "1", "yes"), ("talker", "ok", "no", "1", "yes"),
            ("dead", "timeout", "", "45", "yes"), ("off", "ok", "yes", "1", "yes"), ("paid", "ok", "yes", "1", "no")]]
    assert select(rows, models, log) == {"heavy": [2, 1], "chats": [3]}
    assert select(rows, models, []) == {"heavy": [1, 2, 3, 4, 6]}
    assert select(rows, models, log, {"p"}) == {}
    held = {"heavy": {4, 6}, "chats": {2}}  # 4 timed out and stays, 6 is paid and goes
    assert select(rows, models, log, current=held) == {"heavy": [2, 1, 4], "chats": [3]}
    busy = [{**r, "status": "rate_limit", "tools": ""} if r["id"] == "talker" else r for r in log]
    assert select(rows, models, busy, current={"chats": {3}})["chats"] == [3]
    assert body_for([2, 1]) == [{"modelDbId": 2, "priority": 1, "enabled": True}, {"modelDbId": 1, "priority": 2, "enabled": True}]
    assert [chat_combo(s) for s in (98, 80, 60, 40, 22)] == ["extreme", "heavy", "standard", "light", ""]
    print("ok")


if __name__ == "__main__":
    commands = {"pull": pull, "push": push, "weekly": weekly, "report": report, "check": check}
    command = commands.get(sys.argv[1] if len(sys.argv) > 1 else "")
    if command is None:
        sys.exit("usage: combos.py pull|push|weekly|report|check")
    try:
        command()
    except (OSError, RuntimeError, ValueError, KeyError, EOFError) as error:
        sys.exit(str(error))
