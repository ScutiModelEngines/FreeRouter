"""The free providers FreeRouter knows, in display order.

Addresses are the service names inside the stack.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    default_url: str
    health_url: str
    dashboard: str  # "frame" or "proxy"
    port: int  # published port of its own page
    needs_key: bool


PROVIDERS: dict[str, Provider] = {
    provider.id: provider
    for provider in (
        Provider("freellmapi", "FreeLLMAPI", "http://freellmapi:3001",
                 "http://freellmapi_proxy/health", "frame", 29652, True),
        Provider("omniroute", "OmniRoute", "http://omniroute:20128",
                 "http://omniroute_proxy/health", "frame", 29651, True),
        Provider("freeclaudecode", "FreeClaudeCode", "http://fcc:80",
                 "http://fcc:80/health", "proxy", 29657, True),
    )
}
PROVIDER_IDS: tuple[str, ...] = tuple(PROVIDERS)
