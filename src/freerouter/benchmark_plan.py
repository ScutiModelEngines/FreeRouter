"""Which routes a benchmark may test, and in what order."""
from __future__ import annotations

import re

from .choices import LABELS, catalog_name_choice, matches
from .providers import PROVIDER_IDS
from .registry import TIERS, Registry, RouteEvidence, RouteKey
from .registry.model import _COMBO_ID

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def _valid_token(value: object) -> bool:
    return isinstance(value, str) and bool(value) and not _CONTROL.search(value) and len(value) <= 1024


async def validate_routes(registry: Registry, routes: list[dict] | None, *, include_assumed: bool,
                          automatic_catalog: bool = False, include_ready: bool = False,
                          include_unavailable: bool = False, include_disabled: bool = False,
                          only_routers: set[str] | None = None) -> tuple[
        list[dict], list[dict], dict[RouteKey, RouteEvidence], list[dict]]:
    """(eligible, excluded, evidence of the eligible, all rows). No `routes`: every candidate.

    `include_disabled` also tests routes that are switched off in their service; it may refuse them.
    """
    rows, probe_map = await registry.benchmark_candidates(
        include_assumed=include_assumed, include_unavailable=include_unavailable, include_disabled=include_disabled)
    if routes is None:
        routes = sorted((row for row in rows if (include_ready or not row["smart_eligible"])
                         and (only_routers is None or row["router"] in only_routers)),
                        key=lambda row: (not row["free_verified"], row["last_probe"]))
    by_model = {(row["router"], row["model_id"]): row for row in rows}
    eligible: list[dict] = []
    excluded: list[dict] = []
    selected: dict[RouteKey, RouteEvidence] = {}
    for item in routes:
        router, model_id, upstream_id = item["router"], item["model_id"], item["upstream_id"]
        identity = {"router": router, "model_id": model_id, "upstream_id": upstream_id}
        row = by_model.get((router, model_id))
        reason: str | None = None
        if router not in PROVIDER_IDS:
            reason = "Unknown router."
        elif row and row["upstream_id"] == upstream_id and row["direct"] and not row["available"] and not include_disabled:
            reason = "Disabled in its service."
        elif not _valid_token(model_id) or not _valid_token(upstream_id):
            reason = "Invalid route identity."
        elif _COMBO_ID.match(model_id):
            reason = "Combos and aliases cannot be routes."
        else:
            key = RouteKey(router, model_id, upstream_id)
            if row is None:
                reason = "Route not found in discovery."
            elif row["upstream_id"] != upstream_id or (automatic_catalog and (
                    not row["direct"] or (router not in ("freellmapi", "opencode") and not row["exact"]))):
                reason = "Exact upstream route not established."
            elif not row["available"] and not include_disabled:
                reason = "Route is unavailable."
            elif row["pricing"] == "paid":
                reason = "Route is paid."
            elif row["cooled"]:
                reason = "Route is in cooldown."
            elif key in probe_map:
                approval = probe_map[key]
                eligible.append({**identity, "pricing": "assumed" if approval.assumed else "verified",
                                 "benchmark_only": approval.benchmark_only,
                                 "pricing_source": row["pricing_source"],
                                 "pricing_checked_at": row["pricing_checked_at"]})
                selected[key] = approval
                continue
            elif row["pricing_lookup_pending"]:
                reason = "Official pricing lookup unavailable; preview again later."
            else:
                reason = "Pricing unverified."
        excluded.append({**identity, "reason": reason})
    return eligible, excluded, selected, rows


def routing_plan(rows: list[dict], eligible: list[dict], excluded: list[dict], *,
                 limit: int, automatic: bool, allow_assumed_smart: bool) -> tuple[list[dict], list[dict]]:
    """(the routes to test, what that does for each tier and named model)."""
    def identity(row: dict) -> tuple:
        return row["router"], row["model_id"], row["upstream_id"]

    choices = {identity(row): {choice for choice in LABELS if matches(
        choice, row["router"], row["model_id"], row["benchmark_tier"],
        allow_flat=row.get("imported", False), catalog_name=row.get("catalog_name"))} for row in rows}
    ready = {choice for row in rows if row["smart_eligible"] for choice in choices[identity(row)]}

    def can_prepare(row: dict) -> bool:
        return not row["benchmark_only"] and (row["pricing"] != "assumed" or allow_assumed_smart)

    remaining = eligible.copy()
    scheduled = []
    if automatic:
        uncovered = set(LABELS) - ready
        while uncovered and remaining and len(scheduled) < limit:
            def gain(row: dict) -> int:
                return len(choices.get(identity(row), set()) & uncovered) if can_prepare(row) else 0

            index = max(range(len(remaining)), key=lambda i: gain(remaining[i]))
            if not gain(remaining[index]):
                break
            route = remaining.pop(index)
            scheduled.append(route)
            uncovered -= choices[identity(route)]
    split = limit - len(scheduled)
    scheduled.extend(remaining[:split])
    deferred = remaining[split:]
    # Display catalog spellings separately from strict matches used for routing and priorities.
    unverified_names = {}
    for row in rows:
        name = catalog_name_choice(row["model_id"])
        key = identity(row)
        if name in LABELS and name not in choices[key]:
            unverified_names[key] = name
    unverified_scheduled = {unverified_names.get(identity(row)) for row in scheduled}
    unverified_deferred = {unverified_names.get(identity(row)) for row in deferred}
    unverified_listed = set(unverified_names.values())
    coverage = []
    for choice, label in LABELS.items():
        def covers(row: dict) -> bool:
            return choice in choices.get(identity(row), set())

        planned_count = sum(covers(row) and can_prepare(row) for row in scheduled)
        deferred_count = sum(covers(row) and can_prepare(row) for row in deferred)
        reasons = sorted({row["reason"] for row in excluded if covers(row)})
        if choice in ready:
            status = "Ready"
        elif planned_count:
            status = "Test scheduled"
        elif deferred_count:
            status = "Deferred by request budget"
        elif choice in unverified_scheduled:
            status = "Benchmark scheduled; exact model not verified"
        elif choice in unverified_deferred:
            status = "Benchmark deferred by request budget; exact model not verified"
        elif any(covers(row) for row in eligible):
            status = "Test only; Smart not enabled"
        elif reasons:
            status = "No eligible route"
        elif not automatic and any(choice in group for group in choices.values()):
            status = "Not selected"
        elif choice in unverified_listed:
            status = "Found in catalog; exact model not verified"
        elif choice not in TIERS:
            status = "Not listed in available catalogs"
        else:
            status = "No matching route in available catalogs"
        coverage.append({"id": f"freemodels-{choice}", "label": label, "status": status,
                         "scheduled": planned_count, "deferred": deferred_count, "reasons": reasons})
    return scheduled, coverage
