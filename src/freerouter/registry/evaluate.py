"""Judging routes: cooldowns, recent observations, ranking and what may be approved."""
from __future__ import annotations

import math
import statistics
import time

from ..choices import named_tier
from ..providers import PROVIDER_IDS
from .model import (OBSERVATION_TTL, OPENROUTER_PRICING_URL, PRICING_TTL, TIERS, RouteEvidence, RouteKey,
                    _CatalogRoute, _Discovery, _key_id)


class EvaluateMixin:
    """Needs the price and pick tables set by ``Registry``."""

    # ----- evaluation and ranking -------------------------------------

    @staticmethod
    def _cooldown_until(state: dict, route: _CatalogRoute) -> float:
        router_until = state["cooldowns"].get(f"router:{route.router}", 0.0)
        route_until = state["cooldowns"].get(
            f"route:{route.router}:{(route.upstream_id or '').casefold()}:{route.model_id.casefold()}", 0.0)
        pool_until = 0.0
        if route.quota_pool:
            pool_until = state["cooldowns"].get(f"pool:{route.router}:{route.quota_pool}", 0.0)
        # Pool names are router-local; different routers may still use the same upstream quota.
        upstream_until = 0.0
        if route.upstream_id:
            upstream = route.upstream_id.casefold()
            upstream_until = max((state["cooldowns"].get(f"upstream:{name}:{upstream}", 0.0)
                                  for name in PROVIDER_IDS
                                  if name != route.router or route.router == "omniroute"), default=0.0)
        return max(router_until, route_until, pool_until, upstream_until)

    @staticmethod
    def _recent(history: list[dict], now: float) -> list[dict]:
        return [item for item in history
                if item["kind"] != "learning" and now - OBSERVATION_TTL <= item.get("at", 0.0) <= now]

    @staticmethod
    def _recent_success(history: list[dict], now: float) -> bool:
        # A timeout says the route was slow once, not that it stopped working.
        recent = [item for item in EvaluateMixin._recent(history, now) if item["kind"] != "timeout"]
        return bool(recent and recent[-1]["passed"])

    @staticmethod
    def _recent_stats(history: list[dict], now: float) -> tuple[bool, float, float]:
        recent = EvaluateMixin._recent(history, now)
        if not recent:
            return False, 0.0, math.inf
        passed = [item for item in recent if item["passed"]]
        latencies = [item["total_ms"] if item["total_ms"] is not None else item["first_ms"]
                     for item in passed]
        latencies = [float(value) for value in latencies if value is not None]
        return bool(recent[-1]["passed"]), len(passed) / len(recent), (
            statistics.median(latencies) if latencies else math.inf)

    @staticmethod
    def _score(history: list[dict], now: float) -> float:
        """Smoothed success rate, so 99 of 100 ranks above 1 of 1."""
        recent = EvaluateMixin._recent(history, now)
        return (sum(item["passed"] for item in recent) + 1) / (len(recent) + 2)

    @staticmethod
    def _rank_key(key: RouteKey, history: list[dict], now: float) -> tuple:
        last_passed, _, latency = EvaluateMixin._recent_stats(history, now)
        return (0 if last_passed else 1, -EvaluateMixin._score(history, now), latency,
                key.router, key.model_id, key.upstream_id)

    @staticmethod
    def _first_token_median(history: list[dict], now: float) -> float:
        values = [float(item["first_ms"]) for item in EvaluateMixin._recent(history, now)
                  if item["passed"] and item.get("first_ms") is not None]
        return statistics.median(values) if values else math.inf

    @staticmethod
    def _speed_median(history: list[dict], now: float) -> float:
        """Median output tok/s of recent answers; 0 when never measured."""
        values = [item["tps"] for item in EvaluateMixin._recent(history, now) if item.get("tps")]
        return statistics.median(values) if values else 0.0

    def _usage(self, key_id: str, history: list[dict], now: float) -> tuple[float, float]:
        """(last used, last answered) Unix times from chat history and in-memory picks; 0 when never."""
        chats = [item for item in self._recent(history, now) if item["kind"] == "chat"]
        used = max((item["at"] for item in chats), default=0.0)
        ok = max((item["at"] for item in chats if item["passed"]), default=0.0)
        return max(used, self._picked.get(key_id, 0.0)), ok

    def route_stats(self, key: RouteKey, history: list[dict],
                    now: float) -> tuple[float, float, float, float, float, float]:
        """(score, first-token median ms, last used, last answered, plain success rate,
        output tok/s) for order_by_strategy."""
        _, rate, latency = self._recent_stats(history, now)
        first = self._first_token_median(history, now)
        return (self._score(history, now), first if math.isfinite(first) else latency,
                *self._usage(_key_id(key), history, now), rate, self._speed_median(history, now))

    def note_pick(self, key: RouteKey) -> None:
        """Remember that a request just chose this route."""
        self._picked[_key_id(key)] = time.time()

    def first_token_hint(self, key: RouteKey) -> float | None:
        """Median first-token time (ms), or whole-answer time without one, when this route was last ranked."""
        return self._first_token_ms.get(key)

    def _imported_tier(self, state: dict, key: RouteKey) -> str | None:
        item = state["imported"].get(_key_id(key))
        tier = item.get("tier") if isinstance(item, dict) else None
        return tier if tier in TIERS else None

    def _evaluate(self, state: dict, route: _CatalogRoute, now: float) -> dict:
        key = (RouteKey(route.router, route.model_id, route.upstream_id)
               if route.upstream_id is not None else None)
        service_tier = route.tier
        preferred_tier = named_tier(route.model_id, route.catalog_name)
        evidence = None
        key_id = None
        if key is not None:
            key_id = _key_id(key)
            candidate = state["evidence"].get(key_id)
            if isinstance(candidate, dict) and candidate.get("tier") in TIERS:
                evidence = candidate
        fingerprint = None
        if route.router in state.get("_fingerprints", {}):
            fingerprint = state["_fingerprints"][route.router]

        expired = True
        fingerprint_ok = False
        contradicted = False
        if evidence is not None:
            expired = now >= float(evidence["free_verified_until"])
            fingerprint_ok = fingerprint is not None and evidence["connection_fingerprint"] == fingerprint
            contradicted = (not route.available or route.free_state == "no"
                            or (service_tier is not None
                                and service_tier != (preferred_tier or evidence["tier"]))
                            or (route.upstream_id is not None and route.upstream_id != evidence["upstream_id"]))
        public_id = route.public_price_id
        public_current = now < self._pricing_checked_at + PRICING_TTL
        public_price = self._public_prices.get(public_id) if public_current else None
        price = route.free_state or public_price
        lookup_pending = bool(public_id and route.free_state is None and not public_current)
        # An imported free-verified tier assignment renews while the price lookup still says free; an assumed-free one
        # has no timer (the user's opt-in), and ends only when the route turns paid, disabled or changes connection.
        renewed = bool(expired and evidence is not None and evidence.get("imported") and not evidence["assumed"]
                       and price == "yes")
        manual = bool(evidence is not None and fingerprint_ok and (not expired or renewed) and not contradicted)
        if price == "no" or not route.available or not fingerprint or key is None:
            manual = False
        tier = preferred_tier or service_tier or (evidence["tier"] if manual else None)
        verified = price != "no" and (manual and not evidence["assumed"] or route.exact and price == "yes")
        assumed_allowed = bool(route.exact and not lookup_pending and price is None and tier)
        imported_assumed = bool(manual and evidence and evidence.get("imported") and route.direct
                                and not lookup_pending and price is None and tier)
        approval = None
        if route.available and fingerprint and key and tier:
            imported = bool(evidence and evidence.get("imported"))
            if manual and not evidence["assumed"]:
                until = now + PRICING_TTL if renewed else evidence["free_verified_until"]
                approval = RouteEvidence(key, tier, fingerprint, until, imported=imported)
            if route.exact and price == "yes":
                until = now + PRICING_TTL if route.free_state == "yes" else self._pricing_checked_at + PRICING_TTL
                approval = RouteEvidence(key, tier, fingerprint, until)
            if manual and evidence["assumed"] and (assumed_allowed or imported_assumed):
                approval = RouteEvidence(key, tier, fingerprint, evidence["free_verified_until"],
                                         assumed=True, imported=imported)
        # Only a route that does not work without the lapsed assignment needs a renewal.
        assignment_expired = bool(evidence is not None and expired and not renewed and fingerprint_ok
                                  and not contradicted and route.available and price != "no" and approval is None)
        history = state["local"].get(key_id, []) if key_id is not None else []
        recent_success = self._recent_success(history, now)
        cooldown_until = self._cooldown_until(state, route)
        cooled = cooldown_until > now
        return {
            "approval": approval, "tier": tier, "history": history,
            "free_verified": bool(route.available and verified), "recent_success": recent_success,
            "cooled": cooled, "cooldown_until": cooldown_until,
            "qualified": bool(approval and recent_success),
            "smart_eligible": bool(approval and recent_success and not cooled),
            "pricing": "paid" if price == "no" else "verified" if verified else "assumed" if approval else "unknown",
            "pricing_source": OPENROUTER_PRICING_URL if public_current and public_id and route.free_state is None else None,
            "pricing_checked_at": self._pricing_checked_at if public_current and public_id and route.free_state is None else None,
            "lookup_pending": lookup_pending, "assumed_allowed": assumed_allowed,
            "assignment_expired": assignment_expired,
        }

    def _with_fingerprints(self, state: dict, discovery: _Discovery) -> dict:
        return {**state, "_fingerprints": discovery.fingerprints}
