"""Choose the models of each combo from the CSV and the test log, and save the combos."""
import time
import urllib.parse

from .. import console, csv_file, model_test, sources
from . import files, server
from .names import CHAT_COMBOS, COMBOS, KINDS, NO_COMBO, PREFIX

# One vector size for combo/embeddings. Changing it means re-indexing whatever stored the old vectors.
EMBED_DIM = 1024
STRATEGY = "round-robin"
CHAT_STRATEGY = "priority"  # best model first, the next one only when it fails


def plan(rows: list[dict]) -> dict[str, list[str]]:
    """Group model ids by short combo name, keeping row order. Raises on an unknown combo name."""
    groups: dict[str, list[str]] = {}
    for row in rows:
        name = row["combo"].strip()
        if not name or name in NO_COMBO:
            continue
        if name not in COMBOS:
            raise ValueError(f"unknown combo {name!r} for {row['id']}; use one of {COMBOS}")
        groups.setdefault(name, []).append(row["id"])
    return groups


def working_only(rows: list[dict], results: list[dict], off: set[str] = frozenset(),
                 current: dict[str, set[str]] = {}) -> list[dict]:
    """Drop chat-combo rows that did not test ok, then put the smartest and fastest first.

    A model already in a chat combo (`current`) stays unless it is dead or paid: a rate limit or timeout can pass.
    Other combos only lose rows that tested dead, and stay in file order.
    """
    dead = {r["id"] for r in results if r["status"] in model_test.DEAD or r.get("free") == "no"}
    no_tools = {r["id"] for r in results if r.get("tools") == "no"}
    # A model that answered without calling the test tool leaves its tier for combo/chats. The tiers keep only
    # models that did call it, unless the log has no tool data at all (a log from before the tool test).
    answered = {r["id"] for r in results if r["status"] == "ok"}
    held = {m for members in current.values() for m in members
            if m not in answered and m not in dead and sources.source_of(m) not in off}
    stay_chats = held & current.get("chats", set())
    rows = [{**r, "combo": "chats"} if r["combo"].strip() in CHAT_COMBOS and r["id"] in no_tools | stay_chats else r
            for r in rows]
    tool_models = {r["id"] for r in results if r.get("tools") == "yes"}
    needs_tools = bool(tool_models or no_tools)
    seconds = {r["id"]: float(r["seconds"]) for r in results
               if r["status"] == "ok" and r.get("free") != "no" and sources.source_of(r["id"]) not in off}
    kept = [r for r in rows
            if (r["id"] in seconds or r["id"] in held if r["combo"].strip() in CHAT_COMBOS else r["id"] not in dead)]
    kept = [r for r in kept
            if r["combo"].strip() in COMBOS[4:] or not needs_tools or r["id"] in tool_models or r["id"] in held]
    sizes = {r["id"]: r["detail"] for r in results if str(r.get("detail", "")).startswith("dim=")}
    if sizes:  # a log from before sizes were recorded filters nothing here
        kept = [r for r in kept if r["combo"].strip() != "embeddings" or sizes.get(r["id"]) == f"dim={EMBED_DIM}"]
    return sorted(kept, key=lambda r: (-int(r["score"]), seconds.get(r["id"], float("inf"))) if r["combo"].strip() in CHAT_COMBOS else (0, 0))


def prune(groups: dict[str, list[str]], saved: list[dict], listed: set[str]) -> list[str]:
    """For a combo with no working model, keep its old list minus the names the server no longer lists.

    Adds those lists to `groups` and returns the warnings to print.
    """
    notes = []
    for combo in saved:
        name = combo["name"].removeprefix(PREFIX)
        if not combo["name"].startswith(PREFIX) or name not in COMBOS or name in groups:
            continue
        old = server.members(combo)
        left = [m for m in old if m in listed]
        if left and left != old:
            groups[name] = left
            notes.append(f"{combo['name']}: removing {len(old) - len(left)} models the server no longer lists")
        elif old and not left:  # an empty combo would fail just the same
            notes.append(f"warning: the server lists none of {combo['name']}'s models any more; fix it by hand")
    return notes


def push(ask: bool = True) -> None:
    rows = csv_file.read(files.CSV_PATH)
    key = server.token()
    saved = server.all_combos(key)
    if files.TEST_PATH.exists():
        current = {c["name"].removeprefix(PREFIX): set(server.members(c))
                   for c in saved if c["name"].removeprefix(PREFIX) in CHAT_COMBOS}
        kept = working_only(rows, csv_file.read(files.TEST_PATH), sources.disabled(csv_file.read_optional(files.SOURCES_PATH)), current)
        tested = time.strftime("%Y-%m-%d %H:%M", time.localtime(files.TEST_PATH.stat().st_mtime))
        print(f"test log from {tested}: {len(rows) - len(kept)} models left out (failed, dead or disabled source)")
        rows = kept
    else:
        print("no test log, pushing the CSV unfiltered")
    groups = plan(rows)
    for name in sorted({r["combo"].strip() for r in csv_file.read(files.CSV_PATH) if r["combo"].strip()} - groups.keys() - NO_COMBO):
        print(f"warning: no working model for {PREFIX}{name}; the server keeps its old list")
    existing = {c["name"]: c["id"] for c in saved}
    listed = {m["id"] for kind in KINDS
              for m in server.call("GET", "/v1/models?" + urllib.parse.urlencode({"kind": kind}), key).get("data", [])}
    if listed:  # an empty answer means the server is not ready, not that every model is gone
        for note in prune(groups, saved, listed):
            print(note)
    if "embeddings" in groups:
        # The server judges by the size in its catalog, which can differ from what the model returns.
        listed = {m["id"]: m.get("dimensions") for m in server.call("GET", "/v1/models?kind=embedding", key)["data"]}
        groups["embeddings"] = [m for m in groups["embeddings"] if listed.get(m) in (None, EMBED_DIM)]
    for name in COMBOS:
        if name in groups:
            print(f"{PREFIX}{name}: {len(groups[name])} models, {'update' if PREFIX + name in existing else 'create'}")
    if not groups or ask and not console.confirm("Apply?"):
        print("Nothing changed.")
        return
    for name, models in groups.items():
        full = PREFIX + name
        body = {"name": full, "models": models, "strategy": CHAT_STRATEGY if name in CHAT_COMBOS | {"embeddings"} else STRATEGY}
        try:
            if full in existing:
                server.call("PUT", f"/api/combos/{existing[full]}", key, body)
            else:
                server.call("POST", "/api/combos", key, body)
            print(f"{full}: done")
        except RuntimeError as error:
            print(f"{full}: FAILED {error}")
