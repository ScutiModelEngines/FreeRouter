"""The free providers FreeRouter knows, in display order.

Addresses are the service names inside the stack; OpenLLM is hosted by others.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    default_url: str
    health_url: str | None  # None: no health check
    dashboard: str  # "frame", "proxy" or "link"
    port: int | None  # published port of its own page; None for a hosted one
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
        Provider("openllm", "OpenLLM", "https://www.openllm.sh", None, "link", None, True),
    )
}
PROVIDER_IDS: tuple[str, ...] = tuple(PROVIDERS)
