"""Reading one row of a provider's model list: availability, tier, price, upstream, quota pool and aliases."""
from __future__ import annotations

import hashlib
import math
import re
from functools import lru_cache

from .model import TIERS, _COMBO_ID, _number, _truthy


_ALIAS_TARGET_FIELDS = (
    "alias_of", "aliasOf", "alias_target", "aliasTarget", "target", "targets",
    "canonical_id", "canonicalId", "maps_to", "mapsTo", "upstream_model", "upstreamModel",
)
_EXPLICIT_UPSTREAM_FIELDS = (
    "upstream_id", "upstreamId", "upstream", "connection_id", "connectionId",
    "connection", "provider_id", "providerId", "provider", "keyId", "key_id",
)
_POOL_FIELDS = (
    "quota_pool", "quotaPool", "pool_id", "poolId", "quota_group", "quotaGroup", "pool",
)
# FreeClaudeCode names itself as the owner of every model; its IDs are <prefix>/<provider>/<model>.
_FCC_PREFIXES = ("anthropic/", "claude-3-freecc-no-thinking/")
_NON_CHAT_KINDS = {
    "embedding", "embeddings", "image", "video", "audio", "speech",
    "transcription", "rerank", "music", "moderation",
}


def _normalise_routes_payload(payload: object) -> list[dict] | None:
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        for name in ("data", "models"):
            if isinstance(payload.get(name), list):
                return [row for row in payload[name] if isinstance(row, dict)]
    return None


def _allowed(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str) and value.strip().lower() in {"false", "0", "no", "disabled", "inactive", "unavailable"}:
        return False
    return True


def _row_available(row: dict) -> bool:
    for field in ("available", "enabled", "isActive", "active"):
        if field in row and not _allowed(row[field]):
            return False
    for field in ("disabled", "isDisabled", "is_disabled", "inactive"):
        if field in row and _truthy(row[field]):
            return False
    status = row.get("status")
    if isinstance(status, str) and status.strip().lower() in {"disabled", "inactive", "unavailable", "removed"}:
        return False
    return True


def _meta(row: dict) -> dict:
    for name in ("metadata", "meta"):
        if isinstance(row.get(name), dict):
            return row[name]
    return {}


def _row_kind(row: dict) -> str | None:
    for name in ("kind", "modality"):
        value = row.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip().lower()
    return None


def _service_tier(row: dict) -> str | None:
    for source in (row, _meta(row)):
        for name in ("tier", "combo", "chat_combo", "chatCombo"):
            value = source.get(name)
            if isinstance(value, str) and value.strip().lower() in TIERS:
                return value.strip().lower()
        for name in ("score", "intelligence_score", "intelligenceScore"):
            value = source.get(name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                continue
            score = float(value)
            if score < 30:
                return None
            return "extreme" if score >= 90 else "heavy" if score >= 78 else "standard" if score >= 55 else "light"
    return None


@lru_cache(maxsize=1024)
def _names_a_price(field: str) -> bool:
    return bool(re.search("pric|cost", field, re.I))


def _price_amounts(node: object, priced: bool = False):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "conditions":
                continue
            priced_here = priced or _names_a_price(str(key))
            yield from _price_amounts(value, priced_here)
    elif isinstance(node, list):
        for value in node:
            yield from _price_amounts(value, priced)
    elif priced and not isinstance(node, bool):
        try:
            yield float(node)
        except (TypeError, ValueError):
            pass


def _catalog_free_state(row: dict) -> str | None:
    """Explicit catalog pricing only: "yes" (zero price), "no" (paid), None unknown."""
    values = list(_price_amounts(row))
    explicit = row.get("free")
    if isinstance(explicit, str):
        explicit = explicit.strip().lower()
    is_free = row.get("isFree")
    if (explicit is False or explicit in ("no", "paid", "false")
            or is_free is False or any(value > 0 for value in values)):
        return "no"
    if any(value != 0 for value in values):
        return None
    pricing = row.get("pricing")
    if (explicit is True or explicit in ("yes", "free", "true") or is_free is True
            or (isinstance(pricing, dict)
                and all(_number(pricing.get(key)) == 0 for key in ("prompt", "completion")))):
        return "yes"
    return None


def _single_string(values: list[str]) -> tuple[bool, str | None]:
    """(consistent, value) for a list of explicit identifiers."""
    distinct = sorted(set(values))
    if len(distinct) > 1:
        return False, None
    return True, distinct[0] if distinct else None


def _explicit_upstream(row: dict) -> tuple[bool, str | None]:
    values: list[str] = []
    for source in (row, _meta(row)):
        for name in _EXPLICIT_UPSTREAM_FIELDS:
            value = source.get(name)
            if isinstance(value, dict):
                value = value.get("id") or value.get("name")
            if isinstance(value, str) and value.strip():
                values.append(value.strip())
    consistent, value = _single_string(values)
    return consistent, value


def _derived_upstream(router: str, row: dict, model_id: str) -> str | None:
    meta = _meta(row)
    for source in (row, meta):
        owned = source.get("owned_by") or source.get("ownedBy")
        if isinstance(owned, str) and owned.strip():
            return owned.strip()
    if router in ("omniroute", "freeclaudecode"):
        prefix = model_id.split("/", 1)[0] if "/" in model_id else ""
        if prefix and not _COMBO_ID.match(prefix):
            return prefix
        return None
    if router == "freellmapi":
        platform = row.get("platform") or meta.get("platform")
        key_label = row.get("keyLabel") or meta.get("keyLabel")
        if isinstance(platform, str) and platform.strip():
            if platform.strip() == "custom":
                if isinstance(key_label, str) and key_label.strip():
                    return key_label.strip()
                return None
            return platform.strip()
        if isinstance(key_label, str) and key_label.strip():
            return key_label.strip()
        if "/" in model_id and not model_id.startswith("custom:"):
            prefix = model_id.split("/", 1)[0]
            if prefix and not _COMBO_ID.match(prefix):
                return prefix
    return None


def _metadata_upstream(row: dict) -> tuple[bool, str | None]:
    consistent, explicit = _explicit_upstream(row)
    if not consistent:
        return False, None
    if explicit is not None:
        return True, explicit
    for source in (row, _meta(row)):
        owned = source.get("owned_by") or source.get("ownedBy")
        if isinstance(owned, str) and owned.strip():
            return True, owned.strip()
    return True, None


def _fcc_upstream(router: str, model_id: str) -> str | None:
    if router == "freeclaudecode":
        for prefix in _FCC_PREFIXES:
            provider, _, model = model_id.removeprefix(prefix).partition("/")
            if model_id.startswith(prefix) and provider and model:
                return provider
    return None


def _upstream_of(router: str, row: dict, model_id: str) -> tuple[bool, str | None]:
    if provider := _fcc_upstream(router, model_id):
        return True, provider
    consistent, explicit = _metadata_upstream(row)
    if not consistent:
        return False, None
    if explicit is not None:
        return True, explicit
    return True, _derived_upstream(router, row, model_id)


def _account_id(row: dict) -> str | None:
    for fields in (("keyId", "key_id", "accountId", "account_id"), ("keyLabel",)):
        values = {str(value).strip() for node in (row, _meta(row)) for field in fields
                  if type(value := node.get(field)) in (str, int) and str(value).strip()}
        if values:
            if len(values) != 1:
                return None
            identity = fields[0] + ":" + values.pop()
            return hashlib.sha256(identity.encode()).hexdigest()
    return None


def _pool_of(row: dict) -> str | None:
    values: list[str] = []
    for source in (row, _meta(row)):
        for name in _POOL_FIELDS:
            value = source.get(name)
            if isinstance(value, str) and value.strip():
                values.append(value.strip())
        quota = source.get("quota")
        if isinstance(quota, dict) and isinstance(quota.get("pool_id"), str) and quota["pool_id"].strip():
            values.append(quota["pool_id"].strip())
    consistent, value = _single_string(values)
    return value if consistent else None


def _alias_targets(row: dict) -> tuple[bool, str | None]:
    """(is_alias, single pinned target). Multiple/conflicting targets are ambiguous."""
    values: list[object] = []
    for source in (row, _meta(row)):
        for name in _ALIAS_TARGET_FIELDS:
            if name in source and source[name] not in (None, "", []):
                values.append(source[name])
    flagged = any(_truthy(source.get(name)) for source in (row, _meta(row))
                  for name in ("is_alias", "isAlias", "alias", "aliased"))
    flagged = flagged or row.get("type") == "alias" or _meta(row).get("type") == "alias"
    if not values:
        return flagged, None
    targets: list[str] = []
    for value in values:
        if isinstance(value, str):
            targets.append(value.strip())
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    targets.append(item.strip())
                elif isinstance(item, dict) and isinstance(item.get("model"), str):
                    targets.append(item["model"].strip())
                else:
                    return True, None
        else:
            return True, None
    consistent, target = _single_string([t for t in targets if t])
    if not consistent or target is None:
        return True, None
    return True, target


def _not_a_chat_model(row: dict) -> bool:
    if any(_truthy(source.get(name)) for source in (row, _meta(row))
           for name in ("isCombo", "is_combo", "is_combo_alias")):
        return True
    if row.get("type") == "combo" or _meta(row).get("type") == "combo":
        return True
    kind = _row_kind(row)
    if kind and kind in _NON_CHAT_KINDS:
        return True
    return False
