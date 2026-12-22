"""The saved provider connections: URL and key per provider, and the FreeLLMAPI dashboard login."""
from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse

from .providers import PROVIDER_IDS, PROVIDERS
from .settings_db import SettingsDb

_LOGIN_EMAIL = "freellmapi.login.email"
_LOGIN_PASSWORD = "freellmapi.login.password"


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    key: str = field(repr=False)


def normalise_url(value: str) -> str | None:
    """Only http/https with a host and no credentials, query or fragment.

    Strips a trailing "/" and "/v1". Returns None for anything else.
    """
    try:
        parsed = urlparse(value.strip())
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        return None
    url = parsed.geturl().rstrip("/")
    if url.endswith("/v1"):
        url = url[: -len("/v1")]
    return url


class SourceStore:
    """Blocking calls: run off the event loop."""

    def __init__(self, db: SettingsDb) -> None:
        self._db = db

    def _url(self, provider_id: str) -> str:
        return self._db.get(f"source.{provider_id}.url") or PROVIDERS[provider_id].default_url

    def load(self) -> list[Source]:
        """Usable sources in display order: a valid URL, and a key where one is needed."""
        sources: list[Source] = []
        for provider_id in PROVIDER_IDS:
            url = normalise_url(self._url(provider_id))
            key = self._db.get_secret(f"source.{provider_id}.key") or ""
            if url and (key or not PROVIDERS[provider_id].needs_key):
                sources.append(Source(provider_id, url, key))
        return sources

    def view(self) -> list[dict]:
        """Every provider's connection for the UI. Never a key."""
        return [{"id": provider.id, "label": provider.label, "url": self._url(provider.id),
                 "default_url": provider.default_url, "needs_key": provider.needs_key,
                 "has_key": self._db.has(f"source.{provider.id}.key")}
                for provider in PROVIDERS.values()]

    def save(self, provider_id: str, url: str, key: str | None = None) -> None:
        """`key` None keeps the saved key, "" removes it."""
        if provider_id not in PROVIDERS:
            raise ValueError("Unknown provider.")
        clean = normalise_url(url) if isinstance(url, str) else None
        if not clean:
            raise ValueError("Enter an http or https address without a user name, password, query or fragment.")
        values = {f"source.{provider_id}.url": clean}
        name = f"source.{provider_id}.key"
        if key is None:
            self._db.update(values)
            return
        if not isinstance(key, str):
            raise ValueError("The key must be text.")
        key = key.strip()
        # A key goes into an HTTP header.
        if not (key.isascii() and key.isprintable()):
            raise ValueError("The key has characters that cannot be sent. Paste it again.")
        if key:
            self._db.update(values, {name: key})
        else:
            self._db.update(values, remove=(name,))

    def login(self) -> tuple[str, str] | None:
        email = self._db.get_secret(_LOGIN_EMAIL)
        password = self._db.get_secret(_LOGIN_PASSWORD)
        return (email, password) if email and password else None

    def save_login(self, email: str, password: str) -> None:
        if not (isinstance(email, str) and isinstance(password, str) and email.strip() and password):
            raise ValueError("Enter the dashboard email and password.")
        self._db.update(secrets={_LOGIN_EMAIL: email.strip(), _LOGIN_PASSWORD: password})
