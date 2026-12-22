"""POST /api/move: take over ClaudeBridge's connections, routing state, pins and pinned models.

Body: {client_id, connections: {id: {url, key}}, admin_login?: {email, password}, registry?, pins?, pinned?,
replace?}. registry, pins and pinned are the content of ClaudeBridge's saved files. No answer, error or log
line holds a key, password or token.
"""
from __future__ import annotations

import asyncio
import os
import sqlite3
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import anyio
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..auth import Auth
from ..choices import TIERS, _SLUG
from ..errors import RouterError
from ..pinned import MAX_PINNED, PinnedModels
from ..pins import PinStore, _clean
from ..providers import PROVIDERS
from ..registry import Registry, connection_fingerprint, load_state
from ..settings_db import SecretKeyError
from ..sources import _LOGIN_EMAIL, _LOGIN_PASSWORD, Source, SourceStore, normalise_url
from ..web_request import body_fields, require_ui
from .connections import _check_address

MAX_MOVE_BODY = 16 * 1024 * 1024
MAX_LOGIN = 1024


@dataclass
class _Move:
    connections: dict[str, tuple[str, str]]  # provider -> (old normalised url, key as posted)
    login: tuple[str, str] | None
    registry: dict | None
    bindings: dict | None
    pinned: list[str] | None
    scope_prefix: str
    replace: bool


def _bad(message: str) -> RouterError:
    return RouterError(400, message)


def _text(value: object, limit: int) -> bool:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        return False
    try:
        value.encode()
    except UnicodeEncodeError:  # a lone surrogate cannot be saved
        return False
    return True


def _connections(value: object) -> dict[str, tuple[str, str]]:
    if not isinstance(value, dict) or not value:
        raise _bad("connections must name at least one provider.")
    if set(value) - set(PROVIDERS):
        raise _bad("connections names an unknown provider.")
    result: dict[str, tuple[str, str]] = {}
    for provider_id, entry in value.items():
        if not isinstance(entry, dict) or set(entry) != {"url", "key"}:
            raise _bad(f"The connection of {provider_id} needs a url and a key.")
        url, key = entry["url"], entry["key"]
        _check_address(url, key)
        old_url = normalise_url(url)
        clean = key.strip() if isinstance(key, str) else ""
        if not old_url or not clean or not clean.isascii() or not clean.isprintable():
            raise _bad(f"The address or key of {provider_id} is not usable.")
        result[provider_id] = (old_url, key)
    return result


def _parse(body: dict) -> _Move:
    connections = _connections(body["connections"])

    login = body.get("admin_login")
    if login is not None:
        if not (isinstance(login, dict) and set(login) == {"email", "password"}
                and _text(login["email"], MAX_LOGIN) and _text(login["password"], MAX_LOGIN)):
            raise _bad("admin_login needs an email and a password.")
        login = (login["email"], login["password"])

    registry = body.get("registry")
    if registry is not None:
        try:
            load_state(registry)
        except ValueError as error:
            raise _bad(str(error)) from None

    pins = body.get("pins")
    if pins is not None and not (isinstance(pins, dict) and isinstance(pins.get("bindings"), dict)):
        raise _bad("The pins are malformed.")

    pinned = body.get("pinned")
    if pinned is not None:
        items = pinned.get("pinned") if isinstance(pinned, dict) else None
        if not (isinstance(items, list) and len(items) <= 1000
                and all(isinstance(item, str) and _SLUG.match(item) and item not in TIERS for item in items)):
            raise _bad("The pinned models are malformed.")
        pinned = list(dict.fromkeys(items))[:MAX_PINNED]

    replace = body.get("replace", False)
    if type(replace) is not bool:
        raise _bad("replace must be true or false.")
    return _Move(connections, login, registry, None if pins is None else pins["bindings"], pinned,
                 f"{body['client_id']}:", replace)


def _read_bytes(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _put_back(path: Path, data: bytes | None) -> None:
    if data is None:
        path.unlink(missing_ok=True)
        return
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def routes(auth: Auth, sources: SourceStore, registry: Registry, pins: PinStore,
           pinned: PinnedModels) -> list[Route]:
    lock = asyncio.Lock()
    running: set[asyncio.Task] = set()
    # No store can give back its raw old state, so rollback uses their database, files and locks directly.
    db = sources._db
    files = {"registry": (registry._path, registry._lock), "pins": (pins._path, pins._lock),
             "pinned": (pinned._path, pinned._lock)}

    def occupied() -> bool:
        names = [f"source.{provider_id}.key" for provider_id in PROVIDERS] + [_LOGIN_EMAIL, _LOGIN_PASSWORD]
        return any(db.has(name) for name in names) or any(path.exists() for path, _ in files.values())

    def read_settings(move: _Move) -> tuple[dict, dict, list[str]]:
        """What the move is about to overwrite, as the arguments of db.update."""
        values: dict[str, str] = {}
        secrets: dict[str, str] = {}
        remove: list[str] = []
        names = [(f"source.{provider_id}.url", False) for provider_id in move.connections]
        names += [(f"source.{provider_id}.key", True) for provider_id in move.connections]
        if move.login:
            names += [(_LOGIN_EMAIL, True), (_LOGIN_PASSWORD, True)]
        for name, secret in names:
            old = db.get_secret(name) if secret else db.get(name)
            if old is None:
                remove.append(name)
            else:
                (secrets if secret else values)[name] = old
        return values, secrets, remove

    def save_settings(move: _Move) -> None:
        for provider_id, (_, key) in move.connections.items():
            sources.save(provider_id, PROVIDERS[provider_id].default_url, key)
        if move.login:
            sources.save_login(*move.login)

    async def restore(settings: tuple, saved: dict[str, bytes | None]) -> bool:
        complete = True
        try:
            await asyncio.to_thread(db.update, *settings)
        except (OSError, sqlite3.Error, SecretKeyError):
            complete = False
        for name, data in saved.items():
            path, file_lock = files[name]
            try:
                async with file_lock:
                    await anyio.to_thread.run_sync(_put_back, path, data)
                    if name == "registry":
                        registry._state = None  # read the restored file again, not the copy in memory
            except OSError:
                complete = False
        return complete

    async def save(move: _Move, fingerprints: dict[str, str]) -> None:
        settings = await asyncio.to_thread(read_settings, move)
        posted = {"registry": move.registry, "pins": move.bindings, "pinned": move.pinned}
        saved = {name: await asyncio.to_thread(_read_bytes, files[name][0])
                 for name, value in posted.items() if value is not None}
        try:
            await asyncio.to_thread(save_settings, move)
            if move.registry is not None:
                await registry.import_state(move.registry, fingerprints)
            if move.bindings is not None:
                await pins.import_bindings(move.bindings, move.scope_prefix, fingerprints)
            if move.pinned is not None:
                async with pinned._lock:
                    await anyio.to_thread.run_sync(pinned._write_sync, move.pinned)
        except BaseException:
            if not await restore(settings, saved):
                raise RouterError(500, "The move failed and the old data could not all be restored.") from None
            raise

    async def apply(move: _Move, fingerprints: dict[str, str]) -> None:
        async with lock:
            try:
                if not move.replace and await asyncio.to_thread(occupied):
                    raise RouterError(409, "Connections or routing state already exist. Send replace to overwrite.")
                await save(move, fingerprints)
            # The exception texts can quote what was posted, so none is passed on.
            except SecretKeyError:
                raise RouterError(503, "The saved keys cannot be read. Restore the right secret.key file.") from None
            except (OSError, sqlite3.Error):
                raise RouterError(500, "The move could not be saved. Nothing was changed.") from None
            except ValueError:
                raise _bad("The moved data could not be saved. Nothing was changed.") from None
            finally:
                registry.invalidate_discovery()

    async def post(request: Request) -> Response:
        require_ui(request)
        await auth.require_admin(request)
        body = await body_fields(
            request, {"client_id", "connections", "admin_login", "registry", "pins", "pinned", "replace"},
            {"client_id", "connections"}, limit=MAX_MOVE_BODY)
        clients = await asyncio.to_thread(auth.clients.list)
        if body["client_id"] not in [row["id"] for row in clients]:
            raise RouterError(404, "Unknown client key.")
        move = _parse(body)
        fingerprints = {
            connection_fingerprint(Source(provider_id, url, key)):
                connection_fingerprint(Source(provider_id, PROVIDERS[provider_id].default_url, key.strip()))
            for provider_id, (url, key) in move.connections.items()
        }
        evidence = load_state(move.registry)["evidence"].values() if move.registry is not None else ()
        bindings = _clean(move.bindings or {}, time.time()).values()
        answer = {
            "connections": list(move.connections),
            "admin_login": move.login is not None,
            "evidence": sum(item["connection_fingerprint"] in fingerprints for item in evidence),
            "pins": sum(item["connection_fingerprint"] in fingerprints
                        for scope in bindings for item in scope.values()),
            "pinned": len(move.pinned or ()),
        }
        # Shielded: a cancelled request must not leave half a move behind.
        task = asyncio.create_task(apply(move, fingerprints))
        running.add(task)
        task.add_done_callback(running.discard)
        await asyncio.shield(task)
        return JSONResponse(answer)

    return [Route("/api/move", post, methods=["POST"])]
