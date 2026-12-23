"""FreeModels route discovery, evidence, and local observations.

Saved provider connections come from the ``load_sources`` callable. Discovery only performs
catalog GET requests (never a generation request) and treats an unavailable or malformed
answer as no routes.

Operational state lives in one JSON file under ``data_dir``, read once and kept in memory. It holds route
keys, hashed connection fingerprints, timestamps, latency numbers and what ClaudeBridge
imported earlier; it never holds API keys, prompts, tool arguments or tool
results.
"""
from __future__ import annotations

import asyncio
import math
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from ..choices import choice_of_public, matches, order_by_strategy, strategy_of
from ..sources import Source
from .discovery import DiscoveryMixin
from .evaluate import EvaluateMixin
from .model import PRICING_TTL, TIERS, RouteEvidence, RouteKey, _Discovery, _key_id
from .store import StoreMixin


_STATE_FILE = "freemodels_registry.json"


class Registry(DiscoveryMixin, EvaluateMixin, StoreMixin):
    """FreeModels route registry backed by one JSON file in ``data_dir``."""

    def __init__(self, data_dir: Path, load_sources: Callable[[], list[Source]],
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._dir = Path(data_dir)
        self._path = self._dir / _STATE_FILE
        self._lock = asyncio.Lock()
        self._state: dict | None = None
        self._transport = transport
        self._load_sources = load_sources  # blocking: always called through asyncio.to_thread
        self._discovery_lock = asyncio.Lock()
        self._discovery_renewing: dict[bool, bool] = {}
        self._tasks: set[asyncio.Task] = set()
        self._discovery_cache: dict[bool, tuple[float, _Discovery]] = {}
        self._pricing_lock = asyncio.Lock()
        self._public_prices: dict[str, str] = {}
        self._pricing_checked_at = 0.0
        self._pricing_retry_at = 0.0
        # In memory: when each route was last picked, so concurrent requests spread before their results are saved.
        self._picked: dict[str, float] = {}
        self._first_token_ms: dict[RouteKey, float] = {}

    # ----- public queries ---------------------------------------------

    async def list_candidates(self, *, cached: bool = False, include_unavailable: bool = False) -> list[dict]:
        rows, _ = await self.benchmark_candidates(cached=cached, include_unavailable=include_unavailable)
        return rows

    async def benchmark_candidates(self, *, include_assumed: bool = False,
                                   include_unavailable: bool = False, include_disabled: bool = False,
                                   cached: bool = False) -> tuple[list[dict], dict[RouteKey, RouteEvidence]]:
        """`include_disabled` lists the unavailable routes and approves them too, for measurement only."""
        discovery = await self.discover(include_unavailable=include_unavailable or include_disabled, cached=cached)
        if cached:  # the price lookup may take seconds; the next answer has it
            self._tasks.add(task := asyncio.create_task(self._refresh_pricing(discovery)))
            task.add_done_callback(self._tasks.discard)
        else:
            await self._refresh_pricing(discovery)
        # Thousands of routes: in a thread, so other requests are answered meanwhile.
        return await asyncio.to_thread(self._candidates, discovery, await self._snapshot(),
                                       include_assumed, include_disabled)

    def _candidates(self, discovery: _Discovery, state: dict, include_assumed: bool,
                    include_disabled: bool) -> tuple[list[dict], dict[RouteKey, RouteEvidence]]:
        now = time.time()
        view = self._with_fingerprints(state, discovery)
        rows: list[dict] = []
        approvals: dict[RouteKey, RouteEvidence] = {}
        for route in discovery.routes.values():
            evaluated = self._evaluate(view, route, now)
            approval = evaluated["approval"]
            smart_imported = bool(approval and approval.imported)
            _, success_rate, median_latency = self._recent_stats(evaluated["history"], now)
            key = RouteKey(route.router, route.model_id, route.upstream_id) if route.upstream_id else None
            fingerprint = discovery.fingerprints.get(route.router)
            if (include_assumed and not approval and evaluated["assumed_allowed"]
                    and route.available and key and fingerprint):
                approval = RouteEvidence(key, evaluated["tier"], fingerprint, now + PRICING_TTL, assumed=True)
            if (not approval and route.direct and (route.exact or route.router == "freellmapi")
                    and (route.available or include_disabled) and key and fingerprint and not evaluated["lookup_pending"]
                    and evaluated["pricing"] != "paid"):
                # A callable catalog ID is enough for measurement, not for selecting it in Smart.
                known_free = route.free_state == "yes" or evaluated["pricing"] == "verified"
                if known_free or include_assumed:
                    approval = RouteEvidence(key, evaluated["tier"], fingerprint, now + PRICING_TTL,
                                             assumed=not known_free, benchmark_only=True)
            if approval and not evaluated["cooled"] and (include_assumed or not approval.assumed):
                approvals[approval.key] = approval
            rows.append({
                "router": route.router, "model_id": route.model_id, "upstream_id": route.upstream_id,
                "tier": evaluated["tier"] or (self._imported_tier(state, key) if key else None),
                "benchmark_tier": evaluated["tier"], "exact": route.exact, "direct": route.direct,
                "catalog_name": route.catalog_name, "imported": smart_imported,
                "available": route.available, "free_verified": evaluated["free_verified"],
                "smart_eligible": evaluated["smart_eligible"], "qualified": evaluated["qualified"],
                "pricing": evaluated["pricing"],
                "pricing_source": evaluated["pricing_source"], "pricing_checked_at": evaluated["pricing_checked_at"],
                "pricing_lookup_pending": evaluated["lookup_pending"], "cooled": evaluated["cooled"],
                "assignment_expired": evaluated["assignment_expired"],
                "cooldown_until": evaluated["cooldown_until"], "assumed": bool(approval and approval.assumed),
                "recent_success_rate": success_rate,
                "median_latency_ms": median_latency if math.isfinite(median_latency) else None,
                **self._row_usage(key, evaluated["history"], now),
                "last_probe": max((item["at"] for item in evaluated["history"]
                                   if item["kind"] in ("probe", "learning", "import")), default=0),
            })
        rows.sort(key=lambda row: (row["router"], row["model_id"], row["upstream_id"] or ""))
        return rows, approvals

    def _row_usage(self, key: RouteKey | None, history: list[dict], now: float) -> dict:
        first = self._first_token_median(history, now)
        used, ok = self._usage(_key_id(key), history, now) if key else (0.0, 0.0)
        return {"first_token_ms": first if math.isfinite(first) else None, "last_used_at": used, "last_success_at": ok,
                "tokens_per_s": self._speed_median(history, now)}

    async def eligible(self, *tiers: str, for_probe: bool = False,
                       prefer: RouteKey | None = None) -> list[RouteEvidence]:
        """Routes of each tier or named model in turn, best first. ``prefer`` leads while it is in a tier's
        balanced band."""
        tiers = tuple(tier for tier in tiers if choice_of_public(f"freemodels-{tier}") is not None
                      and (tier in TIERS or not for_probe))
        if not tiers:
            return []
        # The catalog is cached for a few seconds: a request (and each failover) must not refetch every router.
        discovery = await self.discover(cached=True)
        await self._refresh_pricing(discovery)
        return await asyncio.to_thread(self._ranked, discovery, await self._snapshot(), tiers, for_probe, prefer)

    def _ranked(self, discovery: _Discovery, state: dict, tiers: tuple[str, ...], for_probe: bool,
                prefer: RouteKey | None) -> list[RouteEvidence]:
        now = time.time()
        view = self._with_fingerprints(state, discovery)
        found: dict[str, list[tuple[tuple, RouteEvidence]]] = {tier: [] for tier in tiers}
        stats: dict[RouteKey, tuple] = {}
        for route in discovery.routes.values():
            if not route.available or route.upstream_id is None:
                continue
            evaluated = self._evaluate(view, route, now)
            approval = evaluated["approval"]
            if not approval or evaluated["cooled"]:
                continue
            if not for_probe and not evaluated["recent_success"]:
                continue
            fitting = [tier for tier in found if matches(tier, route.router, route.model_id, approval.tier,
                                                         allow_flat=approval.imported,
                                                         catalog_name=route.catalog_name)]
            if not fitting:
                continue
            rank = self._rank_key(approval.key, evaluated["history"], now)
            for tier in fitting:
                found[tier].append(((approval.assumed, rank), approval))
            stats[approval.key] = self.route_stats(approval.key, evaluated["history"], now)
            first = stats[approval.key][1]
            if math.isfinite(first):
                self._first_token_ms[approval.key] = first
        ordered: list[RouteEvidence] = []
        for tier, routes in found.items():
            routes.sort(key=lambda item: item[0])  # a stable base order for ties
            for assumed in (False, True):  # verified-free routes stay ahead of assumed ones
                ordered += order_by_strategy(
                    strategy_of(tier), [value for _, value in routes if value.assumed is assumed],
                    lambda item: stats[item.key], prefer=lambda item: item.key == prefer)
        return ordered


# Example (non-blocking usage):
#   async def main(data_dir):
#       registry = Registry(data_dir, SourceStore(SettingsDb(data_dir)).load)
#       fingerprint = await registry.connection_fingerprint("omniroute")
#       await registry.put_evidence(RouteEvidence(
#           key=RouteKey("omniroute", "openrouter/example:free", "openrouter"),
#           tier="heavy", connection_fingerprint=fingerprint, free_verified_until=time.time() + 3600))
#       routes = await registry.eligible("heavy", for_probe=True)
