"""The saved provider connections: URL and keys per provider, and the FreeLLMAPI dashboard login.

The first key is `source.<provider>.key`. Each further one is `source.<provider>.account.<id>`, with its name beside it.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from urllib.parse import urlparse

from .providers import PROVIDER_IDS, PROVIDERS
from .settings_db import SettingsDb

_LOGIN_EMAIL = "freellmapi.login.email"
_LOGIN_PASSWORD = "freellmapi.login.password"
FIRST = "first"  # the ID of the account whose key the connection fingerprint uses
MAX_ACCOUNTS = 20
MAX_NAME = 40
MAX_FREE_MODELS = 200
_FREE_MODELS = "source.openllm.free_models"  # JSON
# openllm.sh's free plan includes these hosted models (docs and account, 2026-12), until the user saves a list.
OPENLLM_FREE_MODELS = frozenset({
    "openllm/deepseek-v4.1-flash", "openllm/deepseek/deepseek-v4.1-flash", "openllm/qwen/qwen3.7-plus",
})


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    key: str = field(repr=False)
    others: tuple[str, ...] = field(default=(), repr=False)  # keys of the further accounts
    free_models: frozenset[str] = OPENLLM_FREE_MODELS  # used for OpenLLM only, which lists no prices for them

    @property
    def keys(self) -> tuple[str, ...]:
        return self.key, *self.others


@dataclass(frozen=True)
class Account:
    id: str
    name: str
    key: str = field(repr=False)


def _clean_key(key: object) -> str:
    if not isinstance(key, str):
        raise ValueError("The key must be text.")
    key = key.strip()
    # A key goes into an HTTP header.
    if not (key.isascii() and key.isprintable()):
        raise ValueError("The key has characters that cannot be sent. Paste it again.")
    return key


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
        free = self.free_models()
        for provider_id in PROVIDER_IDS:
            url = normalise_url(self._url(provider_id))
            key = self._db.get_secret(f"source.{provider_id}.key") or ""
            if url and (key or not PROVIDERS[provider_id].needs_key):
                others = tuple(self._db.get_secret(name) or "" for name in self._further(provider_id)) if key else ()
                sources.append(Source(provider_id, url, key, tuple(filter(None, others)), free))
        return sources

    def _further(self, provider_id: str) -> list[str]:
        """The setting names of the keys after the first, oldest first."""
        return [name for name in self._db.names(f"source.{provider_id}.account.") if not name.endswith(".name")]

    def accounts(self, provider_id: str) -> list[Account]:
        first = self._db.get_secret(f"source.{provider_id}.key")
        if not first:
            return []
        found = [Account(FIRST, self._db.get(f"source.{provider_id}.key.name") or "Account 1", first)]
        for name in self._further(provider_id):
            if key := self._db.get_secret(name):
                found.append(Account(name.rsplit(".", 1)[1], self._db.get(f"{name}.name") or "Account", key))
        return found

    def add_account(self, provider_id: str, key: str, name: str = "") -> None:
        key = _clean_key(key)
        if not key:
            raise ValueError("Paste the key.")
        if not isinstance(name, str) or len(name.strip()) > MAX_NAME or not name.strip().isprintable():
            raise ValueError(f"The name can have {MAX_NAME} characters at most.")
        saved = self.accounts(provider_id)
        if any(account.key == key for account in saved):
            raise ValueError("This key is already saved.")
        if len(saved) >= MAX_ACCOUNTS:
            raise ValueError(f"A provider can have {MAX_ACCOUNTS} accounts at most.")
        used = {account.name for account in saved}
        name = name.strip() or next(label for number in range(len(saved) + 1, 99)
                                    if (label := f"Account {number}") not in used)
        # Zero-padded time, so the names sort in the order they were added.
        place = f"source.{provider_id}.account.{time.time_ns():020d}" if saved else f"source.{provider_id}.key"
        self._db.update({f"{place}.name": name}, {place: key})

    def remove_account(self, provider_id: str, account_id: str) -> bool:
        """The next account takes the place of a removed first one. False for an unknown ID."""
        saved = self.accounts(provider_id)
        account = next((item for item in saved if item.id == account_id), None)
        if account is None:
            return False
        first = f"source.{provider_id}.key"
        gone = first if account_id == FIRST else f"source.{provider_id}.account.{account_id}"
        if account_id == FIRST and len(saved) > 1:
            heir = saved[1]
            gone = f"source.{provider_id}.account.{heir.id}"
            self._db.update({f"{first}.name": heir.name}, {first: heir.key}, remove=(gone, f"{gone}.name"))
        else:
            self._db.update(remove=(gone, f"{gone}.name"))
        return True

    def free_models(self) -> frozenset[str]:
        saved = self._db.get(_FREE_MODELS)
        return OPENLLM_FREE_MODELS if saved is None else frozenset(json.loads(saved))

    def save_free_models(self, models: object) -> None:
        if (not isinstance(models, list) or len(models) > MAX_FREE_MODELS
                or not all(isinstance(item, str) and item and len(item) <= 1024 and item.isprintable()
                           and item == item.strip() for item in models)):
            raise ValueError(f"Enter at most {MAX_FREE_MODELS} model IDs, one on each line.")
        self._db.set(_FREE_MODELS, json.dumps(sorted(set(models))))

    def view(self) -> list[dict]:
        """Every provider's connection for the UI. Never a key."""
        return [{"id": provider.id, "label": provider.label, "url": self._url(provider.id),
                 "default_url": provider.default_url, "needs_key": provider.needs_key,
                 "has_key": self._db.has(f"source.{provider.id}.key"),
                 **({"free_models": sorted(self.free_models())} if provider.id == "openllm" else {})}
                for provider in PROVIDERS.values()]

    def save(self, provider_id: str, url: str, key: str | None = None) -> None:
        """`key` None keeps the saved keys, "" removes the first one."""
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
        key = _clean_key(key)
        if key:
            self._db.update(values, {name: key})
        else:
            self._db.update(values)
            self.remove_account(provider_id, FIRST)

    def login(self) -> tuple[str, str] | None:
        email = self._db.get_secret(_LOGIN_EMAIL)
        password = self._db.get_secret(_LOGIN_PASSWORD)
        return (email, password) if email and password else None

    def save_login(self, email: str, password: str) -> None:
        if not (isinstance(email, str) and isinstance(password, str) and email.strip() and password):
            raise ValueError("Enter the dashboard email and password.")
        self._db.update(secrets={_LOGIN_EMAIL: email.strip(), _LOGIN_PASSWORD: password})
