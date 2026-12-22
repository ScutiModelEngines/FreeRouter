"""Test helper: give a route a tier and one passed probe, like evidence moved from ClaudeBridge."""
import time

from freerouter.registry import RouteEvidence, RouteKey


async def give_tier(registry, router, model_id, tier="light", assumed=False):
    discovery = await registry.discover()
    key = RouteKey(router, model_id, discovery.routes[router, model_id].upstream_id)
    await registry.put_evidence(RouteEvidence(
        key=key, tier=tier, connection_fingerprint=discovery.fingerprints[router],
        free_verified_until=time.time() + 24 * 3600, assumed=assumed, imported=True))
    await registry.record_probe(key, passed=True, first_ms=None, total_ms=1500)
    registry.invalidate_discovery()
