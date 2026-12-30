"""Judges one route of the catalog: its tier, price, cooldown and what may be approved."""
from __future__ import annotations

from ..choices import named_tier
from ..providers import PROVIDER_IDS
from ..route_names import RouteNames
from .history import still_works
from .model import DEFAULT_TIER, OPENROUTER_PRICING_URL, PRICING_TTL, TIERS, RouteEvidence, RouteKey, _CatalogRoute, _key_id
from .prices import PublicPrices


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
    account_until = (state["cooldowns"].get(f"account:{route.router}:{route.account_id}", 0.0)
                     if route.account_id else 0.0)
    return max(router_until, route_until, pool_until, upstream_until, account_until)


def imported_tier(state: dict, key: RouteKey) -> str | None:
    item = state["imported"].get(_key_id(key))
    tier = item.get("tier") if isinstance(item, dict) else None
    return tier if tier in TIERS else None


class RouteJudge:
    def __init__(self, prices: PublicPrices, names: RouteNames) -> None:
        self._prices = prices
        self._names = names

    def evaluate(self, state: dict, fingerprints: dict[str, str], route: _CatalogRoute, now: float) -> dict:
        key = (RouteKey(route.router, route.model_id, route.upstream_id)
               if route.upstream_id is not None else None)
        service_tier = route.tier
        chosen_tier = self._names.route_tier(route.router, route.model_id, route.catalog_name)
        preferred_tier = chosen_tier or named_tier(route.model_id, route.catalog_name)
        evidence = None
        key_id = None
        if key is not None:
            key_id = _key_id(key)
            candidate = state["evidence"].get(key_id)
            if isinstance(candidate, dict) and candidate.get("tier") in TIERS:
                evidence = candidate
        fingerprint = fingerprints.get(route.router)

        expired = True
        fingerprint_ok = False
        contradicted = False
        if evidence is not None:
            expired = now >= float(evidence["free_verified_until"])
            fingerprint_ok = fingerprint is not None and evidence["connection_fingerprint"] == fingerprint
            contradicted = (not route.available or route.free_state == "no"
                            or (service_tier is not None and chosen_tier is None
                                and service_tier != (preferred_tier or evidence["tier"]))
                            or (route.upstream_id is not None and route.upstream_id != evidence["upstream_id"]))
        public_id = route.public_price_id
        public_current = now < self._prices.checked_at + PRICING_TTL
        public_price = self._prices.get(public_id) if public_current else None
        price = route.free_state or public_price
        lookup_pending = bool(public_id and route.free_state is None and not public_current)
        # An imported free-verified tier assignment renews while the price lookup still says free. Without
        # that the route stays in use as one that may cost money.
        renewed = bool(expired and evidence is not None and evidence.get("imported") and not evidence["assumed"]
                       and price == "yes")
        manual = bool(evidence is not None and fingerprint_ok and (not expired or renewed) and not contradicted)
        if price == "no" or not route.available or not fingerprint or key is None:
            manual = False
        tier = (preferred_tier or service_tier or (evidence["tier"] if evidence and fingerprint_ok else None)
                or (imported_tier(state, key) if key else None) or DEFAULT_TIER)
        # A direct FreeLLMAPI name can be called as it is, so it may serve a tier.
        callable_id = route.direct and (route.exact or route.router == "freellmapi")
        verified = price != "no" and (manual and not evidence["assumed"] or callable_id and price == "yes")
        stopped = key_id is not None and key_id in state["stopped"]
        approval = None
        if route.available and fingerprint and key and not stopped:
            imported = bool(manual and evidence.get("imported"))
            if manual and not evidence["assumed"]:
                until = now + PRICING_TTL if renewed else evidence["free_verified_until"]
                approval = RouteEvidence(key, tier, fingerprint, until, imported=imported)
            if callable_id and price == "yes":
                until = now + PRICING_TTL if route.free_state == "yes" else self._prices.checked_at + PRICING_TTL
                approval = RouteEvidence(key, tier, fingerprint, until, imported=imported)
            if approval is None and (callable_id or imported and route.direct):
                approval = RouteEvidence(key, tier, fingerprint, now + PRICING_TTL, assumed=True,
                                         paid=price == "no" or lookup_pending, imported=imported)
        # Only a route that does not work without the lapsed assignment needs a renewal.
        assignment_expired = bool(evidence is not None and expired and not renewed and fingerprint_ok
                                  and not contradicted and route.available and price != "no" and approval is None)
        history = state["local"].get(key_id, []) if key_id is not None else []
        if chosen_tier:  # the admin's tier makes a pass from before it count
            history = [{**item, "kind": "probe"} if item["kind"] == "learning" else item for item in history]
        works = still_works(history)
        cooldown_until = _cooldown_until(state, route)
        cooled = cooldown_until > now
        return {
            "approval": approval, "tier": tier, "history": history,
            "free_verified": bool(route.available and verified), "works": works,
            "failing": not works and any(item["kind"] != "learning" for item in history),
            "cooled": cooled, "cooldown_until": cooldown_until,
            "qualified": bool(approval and works),
            "smart_eligible": bool(approval and works and not cooled),
            "pricing": "paid" if price == "no" else "verified" if verified else "assumed" if approval else "unknown",
            "pricing_source": OPENROUTER_PRICING_URL if public_current and public_id and route.free_state is None else None,
            "pricing_checked_at": self._prices.checked_at if public_current and public_id and route.free_state is None else None,
            "stopped": stopped,
            "assignment_expired": assignment_expired,
        }
