"""A provider's model list as routes."""
from __future__ import annotations

from .catalog_rows import (_account_id, _alias_targets, _catalog_free_state, _explicit_upstream,
                           _metadata_upstream, _normalise_routes_payload, _not_a_chat_model, _pool_of, _row_available, _service_tier,
                           _upstream_of)
from .model import _CatalogRoute, _COMBO_ID, _valid_key_value


def _parse_catalog(router: str, payload: object, combo_names: set[str]) -> dict[str, _CatalogRoute]:
    rows = _normalise_routes_payload(payload)
    if rows is None:
        return {}
    direct: dict[str, _CatalogRoute] = {}
    aliases: dict[str, tuple[str, dict]] = {}
    rejected: set[str] = set()

    for row in rows:
        model_id = row.get("id")
        if model_id is None:
            model_id = row.get("model")
        if not _valid_key_value(model_id):
            continue
        if _COMBO_ID.match(model_id) or model_id in combo_names:
            rejected.add(model_id)
            continue
        if _not_a_chat_model(row):
            rejected.add(model_id)
            continue
        is_alias, target = _alias_targets(row)
        if is_alias:
            upstream_ok, upstream = _metadata_upstream(row)
        else:
            upstream_ok, upstream = _upstream_of(router, row, model_id)
        if not upstream_ok:
            rejected.add(model_id)
            continue
        available = _row_available(row)
        tier = _service_tier(row)
        free_state = _catalog_free_state(row)
        pool = _pool_of(row)
        if is_alias:
            if target is None or target == model_id:
                rejected.add(model_id)
                continue
            alias = (target, {
                "upstream": upstream, "available": available, "tier": tier,
                "free_state": free_state, "pool": pool,
            })
            if model_id in aliases and aliases[model_id] != alias:
                rejected.add(model_id)
            aliases[model_id] = alias
            continue
        # OmniRoute IDs start with a short name ("fmd/"), its owner field has the full one: they need not match.
        # FreeClaudeCode's plain "claude-*" names are shortcuts to the model set in its admin page: callable as they are.
        exact = upstream is not None and (router in ("omniroute", "freeclaudecode")
                or model_id.startswith(upstream + "/") or _explicit_upstream(row)[1] is not None)
        catalog_name = None
        if router == "freellmapi" and isinstance(row.get("name"), str) and row["name"].strip():
            catalog_name = row["name"].strip()
        route = _CatalogRoute(router, model_id, upstream, tier, available, free_state, pool, exact,
                              catalog_name=catalog_name, account_id=_account_id(row) if router == "freellmapi" else None)
        existing = direct.get(model_id)
        if existing is not None:
            if existing != route:
                rejected.add(model_id)
            continue
        direct[model_id] = route

    rejected.update(direct.keys() & aliases.keys())
    for model_id in rejected:
        direct.pop(model_id, None)

    resolved_aliases = _resolve_aliases(router, direct, aliases, rejected)
    result = dict(direct)
    for model_id, route in resolved_aliases.items():
        if model_id in rejected:
            continue
        if model_id in result:
            if result[model_id] != route:
                result.pop(model_id, None)
            continue
        result[model_id] = route
    for model_id in rejected:
        result.pop(model_id, None)
    return result


def _resolve_aliases(router: str, direct: dict[str, _CatalogRoute], aliases: dict[str, tuple[str, dict]],
                     rejected: set[str]) -> dict[str, _CatalogRoute]:
    """Aliases as routes of the models they point to. Adds the ones that contradict their target to `rejected`."""
    resolved_aliases: dict[str, _CatalogRoute] = {}
    pending = [(model_id, target, info) for model_id, (target, info) in aliases.items()]
    for _ in range(4):
        if not pending:
            break
        next_pending = []
        for alias_id, target, info in pending:
            if alias_id in rejected:
                continue
            target_route = direct.get(target) or resolved_aliases.get(target)
            if target_route is None:
                next_pending.append((alias_id, target, info))
                continue
            if target_route.upstream_id is None:
                rejected.add(alias_id)
                continue
            if info["upstream"] is not None and info["upstream"] != target_route.upstream_id:
                rejected.add(alias_id)
                continue
            if (info["tier"] is not None and target_route.tier is not None
                    and info["tier"] != target_route.tier):
                rejected.add(alias_id)
                continue
            # Pricing must come from the pinned route; alias metadata is not proof.
            if info["free_state"] == "no" or target_route.free_state == "no":
                alias_free = "no"
            elif target_route.free_state == "yes":
                alias_free = "yes"
            else:
                alias_free = None
            route = _CatalogRoute(
                router, alias_id, target_route.upstream_id,
                info["tier"] if info["tier"] is not None else target_route.tier,
                info["available"] and target_route.available, alias_free,
                target_route.quota_pool or info["pool"], direct=False,
                account_id=target_route.account_id,
            )
            existing = resolved_aliases.get(alias_id)
            if existing is not None and existing != route:
                rejected.add(alias_id)
                resolved_aliases.pop(alias_id, None)
                continue
            resolved_aliases[alias_id] = route
        pending = next_pending
    for alias_id, _, _ in pending:
        rejected.add(alias_id)
    return resolved_aliases
