"""Which routes exist, what is known about them and which may answer a tier or named model."""
from __future__ import annotations

import asyncio
import math
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from ..choices import choice_of_public, order_by_strategy, public_id, strategy_of
from ..route_names import RouteNames
from ..sources import Source
from .discovery import Catalog
from .history import first_token_median, rank_key, recent_stats, score, speed_median
from .judge import RouteJudge
from .labels import RouteLabels
from .model import PRICING_TTL, TIERS, RouteEvidence, RouteKey, _Discovery, _key_id
from .prices import PublicPrices
from .records import RouteRecords
from .route_use import RouteUse
from .state_file import StateFile

_STATE_FILE = "freemodels_registry.json"
_WARM_UP_RETRIES = (5, 10, 20, 40, 80)  # seconds between the tries


class Registry:
    def __init__(self, data_dir: Path, load_sources: Callable[[], list[Source]],
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.transport = transport
        self.state_file = StateFile(Path(data_dir) / _STATE_FILE)
        self.catalog = Catalog(load_sources, transport)
        self.records = RouteRecords(self.state_file, self.catalog)
        self.use = RouteUse()
        self.names = RouteNames(data_dir)
        self._prices = PublicPrices(transport)
        self.labels = RouteLabels()
        self._judge = RouteJudge(self._prices, self.names)
        self._tasks: set[asyncio.Task] = set()

    async def warm_up(self) -> None:
        """Loads the catalog at startup, again for a while when a provider lists nothing yet: it may start later."""
        for delay in (0, *_WARM_UP_RETRIES):
            await asyncio.sleep(delay)
            try:
                discovery = await (self.catalog.reload(False) if delay else self.catalog.discover(cached=True))
                await self._prices.refresh(discovery)
                await self.state_file.snapshot()
            except Exception:
                continue  # the first request that needs the catalog loads it
            if discovery.routers.keys() <= {route.router for route in discovery.routes.values()}:
                return

    async def list_candidates(self, *, cached: bool = False, include_unavailable: bool = False) -> list[dict]:
        rows, _ = await self.benchmark_candidates(cached=cached, include_unavailable=include_unavailable)
        return rows

    async def benchmark_candidates(self, *, include_assumed: bool = False,
                                   include_unavailable: bool = False, include_disabled: bool = False,
                                   cached: bool = False) -> tuple[list[dict], dict[RouteKey, RouteEvidence]]:
        """`include_disabled` lists the unavailable routes and approves them too, for measurement only."""
        discovery = await self.catalog.discover(include_unavailable=include_unavailable or include_disabled, cached=cached)
        if cached:  # the price lookup may take seconds; the next answer has it
            self._tasks.add(task := asyncio.create_task(self._prices.refresh(discovery)))
            task.add_done_callback(self._tasks.discard)
        else:
            await self._prices.refresh(discovery)
        # Thousands of routes: in a thread, so other requests are answered meanwhile.
        return await asyncio.to_thread(self._candidates, discovery, await self.state_file.snapshot(),
                                       include_assumed, include_disabled)

    async def route_status(self, evidence: RouteEvidence, *, include_assumed: bool,
                           include_disabled: bool) -> tuple[bool, float]:
        """Whether one route may still be tested; if not, when it may be tried again when it is cooling."""
        discovery = await self.catalog.discover(include_unavailable=include_disabled, cached=True)
        route = discovery.route(evidence.key.router, evidence.key.model_id)
        if route is None or route.upstream_id != evidence.key.upstream_id:
            return False, 0.0
        state = await self.state_file.snapshot()
        now = time.time()
        evaluated = self._judge.evaluate(state, discovery.fingerprints, route, now)
        approval = self._candidate_approval(route, evidence.key, discovery.fingerprints.get(route.router),
                                            evaluated, now, include_assumed, include_disabled)
        if approval and not evaluated["cooled"] and (include_assumed or not approval.assumed):
            if (approval.tier == evidence.tier and approval.assumed == evidence.assumed
                    and approval.benchmark_only == evidence.benchmark_only
                    and approval.connection_fingerprint == evidence.connection_fingerprint):
                return True, 0.0
        return (False, float(evaluated["cooldown_until"] or 0.0)) if evaluated["cooled"] else (False, 0.0)

    def _candidate_approval(self, route, key: RouteKey | None, fingerprint: str | None, evaluated: dict,
                            now: float, include_assumed: bool, include_disabled: bool) -> RouteEvidence | None:
        approval = evaluated["approval"]
        if (not approval and include_disabled and not route.available and not evaluated["stopped"]
                and route.direct and (route.exact or route.router == "freellmapi") and key and fingerprint):
            known_free = route.free_state == "yes" or evaluated["pricing"] == "verified"
            if known_free or include_assumed:
                approval = RouteEvidence(key, evaluated["tier"], fingerprint, now + PRICING_TTL,
                                         assumed=not known_free,
                                         paid=evaluated["pricing"] == "paid", benchmark_only=True)
        return approval

    def _candidates(self, discovery: _Discovery, state: dict, include_assumed: bool,
                    include_disabled: bool) -> tuple[list[dict], dict[RouteKey, RouteEvidence]]:
        now = time.time()
        rows: list[dict] = []
        approvals: dict[RouteKey, RouteEvidence] = {}
        for route in discovery.routes.values():
            evaluated = self._judge.evaluate(state, discovery.fingerprints, route, now)
            smart_imported = bool(evaluated["approval"] and evaluated["approval"].imported)
            key = RouteKey(route.router, route.model_id, route.upstream_id) if route.upstream_id else None
            history = self.labels.added_to(evaluated["history"], key)
            _, success_rate, median_latency = recent_stats(history, now)
            fingerprint = discovery.fingerprints.get(route.router)
            approval = self._candidate_approval(route, key, fingerprint, evaluated, now,
                                                include_assumed, include_disabled)
            if approval and not evaluated["cooled"] and (include_assumed or not approval.assumed):
                approvals[approval.key] = approval
            rows.append({
                "router": route.router, "model_id": route.model_id, "upstream_id": route.upstream_id,
                "tier": evaluated["tier"], "stopped": evaluated["stopped"], "exact": route.exact, "direct": route.direct,
                "catalog_name": route.catalog_name, "imported": smart_imported,
                "choice": self.names.shown(route.router, route.model_id, route.catalog_name),
                "names": sorted(self.names.exact(route.router, route.model_id, route.catalog_name,
                                                 allow_flat=smart_imported)),
                "available": route.available, "free_verified": evaluated["free_verified"],
                "smart_eligible": evaluated["smart_eligible"], "qualified": evaluated["qualified"],
                "failing": evaluated["failing"], "score": score(history, now),
                "pricing": evaluated["pricing"],
                "pricing_source": evaluated["pricing_source"], "pricing_checked_at": evaluated["pricing_checked_at"],
                "cooled": evaluated["cooled"],
                "assignment_expired": evaluated["assignment_expired"],
                "cooldown_until": evaluated["cooldown_until"], "assumed": bool(approval and approval.assumed),
                "recent_success_rate": success_rate,
                "median_latency_ms": median_latency if math.isfinite(median_latency) else None,
                **self._row_usage(key, history, now),
                "last_probe": max((item["at"] for item in evaluated["history"]
                                   if item["kind"] in ("probe", "learning", "import")), default=0),
            })
        rows.sort(key=lambda row: (row["router"], row["model_id"], row["upstream_id"] or ""))
        return rows, approvals

    def _row_usage(self, key: RouteKey | None, history: list[dict], now: float) -> dict:
        first = first_token_median(history, now)
        used, ok = self.use.usage(_key_id(key), history, now) if key else (0.0, 0.0)
        return {"first_token_ms": first if math.isfinite(first) else None, "last_used_at": used, "last_success_at": ok,
                "tokens_per_s": speed_median(history, now)}

    async def eligible(self, *tiers: str, for_probe: bool = False,
                       prefer: RouteKey | None = None) -> list[RouteEvidence]:
        """Routes of each tier or named model in turn, best first. ``prefer`` leads while it is in a tier's
        balanced band."""
        tiers = tuple(tier for tier in tiers if choice_of_public(public_id(tier)) is not None
                      and (tier in TIERS or not for_probe))
        if not tiers:
            return []
        # The catalog is cached for a few seconds: a request (and each failover) must not refetch every router.
        discovery = await self.catalog.discover(cached=True)
        await self._prices.refresh(discovery)
        return await asyncio.to_thread(self._ranked, discovery, await self.state_file.snapshot(), tiers, for_probe, prefer)

    def _ranked(self, discovery: _Discovery, state: dict, tiers: tuple[str, ...], for_probe: bool,
                prefer: RouteKey | None) -> list[RouteEvidence]:
        now = time.time()
        found: dict[str, list[tuple[tuple, RouteEvidence]]] = {tier: [] for tier in tiers}
        stats: dict[RouteKey, tuple] = {}
        named = any(tier not in TIERS for tier in tiers)
        for route in discovery.routes.values():
            if not route.available or route.upstream_id is None:
                continue
            evaluated = self._judge.evaluate(state, discovery.fingerprints, route, now)
            approval = evaluated["approval"]
            if not approval or evaluated["cooled"]:
                continue
            if not for_probe and not evaluated["works"]:
                continue
            names = {approval.tier} | (self.names.exact(
                route.router, route.model_id, route.catalog_name, allow_flat=approval.imported) if named else set())
            fitting = [tier for tier in found if tier in names]
            if not fitting:
                continue
            history = self.labels.added_to(evaluated["history"], approval.key)
            rank = rank_key(approval.key, history, now)
            for tier in fitting:
                found[tier].append((rank, approval))
            stats[approval.key] = self.use.stats(approval.key, history, now)
            first = stats[approval.key][1]
            if math.isfinite(first):
                self.use.note_first_token(approval.key, first)
        ordered: list[RouteEvidence] = []
        for tier, routes in found.items():
            routes.sort(key=lambda item: item[0])  # a stable base order for ties
            for cost in ((False, False), (True, False), (True, True)):  # free, unknown price, paid
                ordered += order_by_strategy(
                    strategy_of(tier), [value for _, value in routes if (value.assumed, value.paid) == cost],
                    lambda item: stats[item.key], prefer=lambda item: item.key == prefer)
        ordered.sort(key=lambda item: item.paid)  # after the free routes of every tier asked for
        return ordered

    async def chosen_tier(self, key: RouteKey) -> str | None:
        """The tier the admin gave the model of this route."""
        route = (await self.catalog.discover(cached=True)).route(key.router, key.model_id)
        return self.names.route_tier(key.router, key.model_id, route.catalog_name if route else None)

    async def renew_expired(self) -> int:
        return await self.records.renew({RouteKey(row["router"], row["model_id"], row["upstream_id"])
                                         for row in await self.list_candidates() if row["assignment_expired"]})
