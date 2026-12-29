"""Route keys, evidence, the connection fingerprint and the value checks every registry module shares."""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache

from ..providers import PROVIDER_IDS
from ..sources import Source


TIERS: tuple[str, ...] = ("light", "standard", "heavy", "extreme")
DEFAULT_TIER = "light"  # of a route that nothing gives a tier
PUBLIC_MODEL_PREFIX = "freemodels-"

OBSERVATION_TTL = 7 * 24 * 3600  # recent local tool round trip / ranking window
SIBLING_COOLDOWN_CAP = 3600.0  # longest rest one route's limit gives the other routes of its upstream
_MAX_HISTORY = 100
OPENROUTER_PRICING_URL = "https://openrouter.ai/api/v1/models"
PRICING_TTL = 24 * 3600
NO_EXPIRY = 4102444800.0  # 2100-01-01: an assignment that the user renewed has no timer
_COMBO_ID = re.compile(r"^(?:combo/|auto$|auto/|auto:|default$)", re.I)
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def public_model_id(tier: str) -> str:
    if tier not in TIERS:
        raise ValueError("Unknown FreeModels tier.")
    return PUBLIC_MODEL_PREFIX + tier


@dataclass(frozen=True)
class RouteKey:
    router: str
    model_id: str
    upstream_id: str


@dataclass(frozen=True)
class RouteEvidence:
    key: RouteKey
    tier: str | None
    connection_fingerprint: str
    free_verified_until: float
    assumed: bool = False  # it may cost money: its price is unknown, or it is paid
    paid: bool = False  # known to cost money, or its price could not be looked up: used last
    benchmark_only: bool = False
    imported: bool = False


def connection_fingerprint(source: Source) -> str:
    """A stable non-secret fingerprint of a saved router connection."""
    material = f"{source.name}\0{_base_url(source.url)}\0{source.key}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _base_url(url: str) -> str:
    base = str(url).rstrip("/")
    return base[:-3] if base.endswith("/v1") else base


@dataclass(frozen=True)
class _CatalogRoute:
    router: str
    model_id: str
    upstream_id: str | None
    tier: str | None
    available: bool
    free_state: str | None
    quota_pool: str | None
    exact: bool = False
    direct: bool = True
    catalog_name: str | None = None

    @property
    def public_price_id(self) -> str | None:
        prefix = "openrouter/"
        if (self.exact and self.upstream_id == "openrouter" and self.model_id.startswith(prefix)
                and self.model_id.count("/") == 2):
            return self.model_id[len(prefix):]
        return None


@dataclass
class _Discovery:
    routers: dict[str, Source]
    fingerprints: dict[str, str]
    routes: dict[tuple[str, str], _CatalogRoute]

    def route(self, router: str, model_id: str) -> _CatalogRoute | None:
        return self.routes.get((router, model_id))


@lru_cache(maxsize=65536)
def _key_id(key: RouteKey) -> str:
    return json.dumps([key.router, key.model_id, key.upstream_id], ensure_ascii=False)


def _key_fields(key_id: str) -> tuple[str, str, str] | None:
    try:
        parts = json.loads(key_id)
    except (TypeError, ValueError):
        return None
    if (isinstance(parts, list) and len(parts) == 3
            and all(isinstance(part, str) and part for part in parts)):
        return parts[0], parts[1], parts[2]
    return None


def _valid_key_value(value: object) -> bool:
    return isinstance(value, str) and bool(value) and not _CONTROL.search(value) and len(value) <= 1024


def _validate_key(key: RouteKey) -> None:
    if not isinstance(key, RouteKey):
        raise ValueError("key must be a RouteKey.")
    if key.router not in PROVIDER_IDS:
        raise ValueError("Unknown router.")
    if not _valid_key_value(key.model_id) or not _valid_key_value(key.upstream_id):
        raise ValueError("Invalid route key.")
    if _COMBO_ID.match(key.model_id):
        raise ValueError("Combos and aliases cannot be routes.")


def _number(value: object, *, non_negative: bool = True) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        try:
            if isinstance(value, bool) or value is None:
                return None
            value = float(value)
        except (TypeError, ValueError):
            return None
    number = float(value)
    if not math.isfinite(number) or (non_negative and number < 0):
        return None
    return number


def _truthy(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return isinstance(value, str) and value.strip().lower() in {"1", "true", "yes"}
