"""Choose the models of each chat chain from the CSV and the test log, and save the chains.

The order only matters for a chain whose strategy is Manual order; new chains are made that way and
existing chains keep theirs.
"""
from .. import console, csv_file, sources, tiers
from . import files, server, stats
from .models import request_name, source_of
from .switches import OFF

COMBOS = ["light", "standard", "heavy", "extreme", "chats"]  # chats: models that do not call tools


def propose(model: dict) -> dict:
    score = tiers.intel(model["modelId"].lower())[0]
    return {"score": score, "combo": tiers.chat_combo(score)}


def pull() -> None:
    stats.pull(propose, ["score", "combo"])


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
            result = tested.get(request_name(model)) or {}
            if result.get("free") == "no" or result.get("status") in OFF or source_of(model) in off:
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
    stats.push()  # first, so a model switched on in the CSV can join a chain
    push_chains()


def push_chains(ask: bool = True) -> None:
    rows = csv_file.read(files.CSV_PATH)
    if rows and "combo" not in rows[0]:
        raise ValueError(".analysis/_models.csv has no combo column; run pull first")
    results = csv_file.read_optional(files.TEST_PATH)
    if not files.TEST_PATH.exists():
        print("no test log, building the chains from the CSV unfiltered")
    token = server.login()
    models = {str(m["id"]): m for m in server.call("GET", "/api/models", token)}
    existing = {p["name"].lower(): p for p in server.call("GET", "/api/profiles", token)}
    saved = {name: [m["model_db_id"] for m in server.call("GET", f"/api/profiles/{existing[name]['id']}/models", token)
                    if m["enabled"]] for name in COMBOS if name in existing}  # in priority order
    groups = select(rows, models, results, sources.disabled(csv_file.read_optional(files.SOURCES_PATH)),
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
    if not todo or ask and not console.confirm(f"Apply {len(todo)} chain(s)?"):
        print("No chain changed.")
        return
    for name, profile, body in todo:
        try:
            if not profile:
                profile = server.call("POST", "/api/profiles", token, {"name": name, "empty": True})
                server.call("PUT", f"/api/profiles/{profile['id']}", token, {"routing_strategy": "priority"})
            # Not PUT /api/fallback?profile=: older servers ignore the parameter there and write to the active chain.
            server.call("PUT", f"/api/profiles/{profile['id']}/reorder", token, body)
            saved = server.call("GET", f"/api/profiles/{profile['id']}/models", token)
            if [m["model_db_id"] for m in saved if m["enabled"]] != [r["modelDbId"] for r in body]:
                raise RuntimeError("the server did not keep the pushed list")
            print(f"{name}: done")
        except RuntimeError as error:
            print(f"{name}: FAILED {error}")
