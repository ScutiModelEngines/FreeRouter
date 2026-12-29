"""What the admin UI and /v1/models show of the registry: tiers, named models and their routes."""
from __future__ import annotations

import asyncio
import math

from .choices import (AUTO, DEFAULT_PINNED, LABELS, STRATEGY_TEXT, TIER_RANK, choice_label,
                      choice_of_public, order_by_strategy, order_models, public_id, strategy_of)
from .pinned import PinnedModels
from .route_names import RouteNames
from .registry import TIERS, Registry, public_model_id
from .sources import Source, SourceStore

SMART_ROUTING_STRATEGY = [
    "Every route of this tier that passed a test is used, whatever its price. A model without a tier counts as Light.",
    "Free routes go first, then routes with an unknown price. Paid routes go last, after the free routes of every tier tried.",
    STRATEGY_TEXT["balanced"],
    "Cooled or unavailable routes are skipped. Active tool turns stay pinned to their route.",
    "A limit or connection failure before the answer starts moves the request to the next route; when this tier "
    "has none left, the tiers above it follow. Extreme has none above it, so Heavy follows.",
    "A route gets three times its usual first-token time, or answer time if that is unknown (10 to 30 s), to start before the next one is tried.",
]
SMART_NAMED_STRATEGY = [
    "Only exact routes for this named model are used across OmniRoute and FreeLLMAPI; no different release or tier is substituted.",
    "Free routes go first, then routes with an unknown price, then paid ones.",
    "Within each pricing group, routes follow this model's own strategy (first line).",
    "Cooled or unavailable routes are skipped. Active tool turns stay pinned to their route.",
    "A limit or connection failure before the answer starts moves the request to the next route.",
    "A route gets three times its usual first-token time, or answer time if that is unknown (10 to 30 s), to start before the next one is tried.",
]
_SMART_FIELDS = ("router", "model_id", "upstream_id", "pricing", "assumed", "recent_success_rate",
                 "median_latency_ms", "first_token_ms", "tokens_per_s", "last_used_at", "last_success_at", "cooled",
                 "cooldown_until", "score")


def tiers_from_rows(rows: list[dict]) -> list[dict]:
    return [{"id": public_model_id(tier), "label": LABELS[tier],
             "available": any(row.get("smart_eligible") and row.get("tier") == tier for row in rows)}
            for tier in TIERS]


def models_from_rows(rows: list[dict], pinned: list[str] | None = None) -> list[dict]:
    """Tiers, then every named model found in the catalog or pinned; ordered for the picker."""
    pinned = set(DEFAULT_PINNED if pinned is None else pinned)
    found: dict[str, dict] = {}
    for row in rows:
        choice = row["choice"]
        if choice is None:
            continue
        item = found.setdefault(choice, {"available": False, "tier": None})
        if row["smart_eligible"] and choice in row["names"]:
            item["available"] = True
        if TIER_RANK.get(row.get("tier"), 4) < TIER_RANK.get(item["tier"], 4):
            item["tier"] = row.get("tier")
    for choice in pinned:
        found.setdefault(choice, {"available": False, "tier": None})
    models = [{"id": public_id(tier), "label": LABELS[tier], "tier": tier, "pinned": False, "group": 0,
               "available": any(row.get("smart_eligible") and row.get("tier") == tier for row in rows)}
              for tier in TIERS]
    models.append({"id": public_id(AUTO), "label": LABELS[AUTO], "tier": None, "pinned": False, "group": 0,
                   "available": any(row.get("smart_eligible") and row.get("tier") in TIERS for row in rows)})
    models += [{"id": public_id(choice), "label": choice_label(choice), "tier": item["tier"],
                "pinned": choice in pinned, "group": 1 if choice in pinned else 2,
                "available": item["available"]} for choice, item in found.items()]
    return order_models(models)


async def choices(registry: Registry, pinned: PinnedModels) -> dict:
    rows = await registry.list_candidates(cached=True)
    models = await asyncio.to_thread(models_from_rows, rows, await pinned.get())
    return {"models": models, "tiers": tiers_from_rows(rows)}


def _stats(route: dict) -> tuple:
    latency = route["first_token_ms"] if route["first_token_ms"] is not None else route["median_latency_ms"]
    return (route["score"], latency if latency is not None else math.inf,
            route["last_used_at"], route["last_success_at"], route["recent_success_rate"], route["tokens_per_s"])


def _sorted_routes(routes: list[dict], choice: str) -> list[dict]:
    """The same order the router uses: the choice's strategy within free, then unknown price, then paid, then cooled routes."""
    routes = sorted(routes, key=lambda route: (-_stats(route)[0], _stats(route)[1], route["router"],
                                               route["model_id"], route["upstream_id"] or ""))
    groups: dict[tuple, list[dict]] = {}
    for route in routes:
        groups.setdefault((route["cooled"], route["pricing"] == "paid", route["assumed"]), []).append(route)
    return [route for group in sorted(groups)
            for route in order_by_strategy(strategy_of(choice), groups[group], _stats)]


async def state(registry: Registry, pinned: PinnedModels, sources: SourceStore,
                include_unavailable: bool, cached: bool = False) -> dict:
    """The whole models page, apart from the saved dashboard login."""
    rows = await registry.list_candidates(cached=cached, include_unavailable=include_unavailable)
    return await asyncio.to_thread(_state, rows, await pinned.get(),
                                   await asyncio.to_thread(sources.load), registry.names)


def _missing(row: dict) -> str:
    """What keeps an exact, available route out of Smart."""
    if row["stopped"]:
        return "Stopped by you"
    return "Failed its last tests" if row["failing"] else "Needs a passed test"


def _state(rows: list[dict], pinned: list[str], sources: list[Source], names: RouteNames) -> dict:
    models = models_from_rows(rows, pinned)
    named = {choice_of_public(model["id"]): {**model, "routes": [], "smart_routes": []}
             for model in models if choice_of_public(model["id"]) not in (*TIERS, AUTO)}
    tier_routes: dict[str, list[dict]] = {tier: [] for tier in TIERS}
    for row in rows:
        if row["qualified"]:
            smart_route = {name: row[name] for name in _SMART_FIELDS}
            if row["tier"] in tier_routes:
                tier_routes[row["tier"]].append(smart_route)
            for choice in named.keys() & set(row["names"]):
                named[choice]["smart_routes"].append({**smart_route})
        model_id, router = row["model_id"], row["router"]
        choice = row["choice"]
        if choice is None or choice not in named:
            continue
        exact = choice in row["names"]
        if exact and row["smart_eligible"]:
            status = "Ready"
        elif not row["available"]:
            status = "Route unavailable"
        elif not exact or (not row["exact"] and not row["imported"]):
            status = "Exact model not verified"
        elif row["cooled"]:
            status = "In cooldown"
        else:
            status = _missing(row)
        named[choice]["routes"].append({"router": router, "model_id": model_id, "status": status,
                                        "upstream_id": row["upstream_id"], "assumed": row["assumed"],
                                        "tier": row["tier"], "pricing": row["pricing"],
                                        "stopped": row["stopped"],
                                        "moved": names.is_moved(router, model_id)})
    tiers = tiers_from_rows(rows)
    for tier in tiers:
        choice = choice_of_public(tier["id"])
        tier["routes"] = _sorted_routes(tier_routes[choice], choice)
    merged = names.merged()
    for choice, model in named.items():
        model["smart_routes"] = _sorted_routes(model["smart_routes"], choice)
        model["merged"] = [{"id": public_id(name), "label": choice_label(name)} for name in merged.get(choice, [])]
        model["chosen_tier"] = names.tier(choice)
        model["strategy"] = [STRATEGY_TEXT[strategy_of(choice)]]
    counts = {source.name: [0, 0] for source in sources}
    for row in rows:
        count = counts.setdefault(row["router"], [0, 0])
        count[0 if row["available"] else 1] += 1
    return {"tiers": tiers, "models": models,
            "sources": [{"router": name, "available": count[0], "disabled": count[1]}
                        for name, count in sorted(counts.items())],
            "named_models": [named[choice_of_public(model["id"])] for model in models
                             if choice_of_public(model["id"]) in named],  # AUTO is not in named
            "strategy": SMART_ROUTING_STRATEGY, "named_strategy": SMART_NAMED_STRATEGY,
            "expired_assignments": sum(bool(row["assignment_expired"]) for row in rows),
            "candidates": rows}
