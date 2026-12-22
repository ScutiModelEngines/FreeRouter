"""Move ClaudeBridge's FreeModels setup into FreeRouter. Run it once, on the Windows PC that has ClaudeBridge.

Usage: python tools/move_from_claudebridge.py [--replace]

Reads %USERPROFILE%\\.claude-bridge (or BRIDGE_AUTH_DIR): the saved provider keys, the FreeLLMAPI dashboard login,
routing state, tool pins and pinned models. It asks for FreeRouter's address, its admin password and the client
key that open conversations are filed under, shows what it found, and sends it to POST /api/move only after a
typed "yes". --replace overwrites what FreeRouter already holds, for a second run. Nothing on this PC changes,
and no secret is printed except a client key made here, which is shown once. Standard library only.
"""
from __future__ import annotations

import argparse
import ctypes
import getpass
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.request
from ctypes import wintypes
from pathlib import Path
from urllib.parse import urlparse

PROVIDERS = {"freellmapi": "FreeLLMAPI", "omniroute": "OmniRoute", "freeclaudecode": "FreeClaudeCode",
             "ninerouter": "9Router", "openllm": "OpenLLM", "opencode": "OpenCode"}
STATE_FILES = {"registry": "freemodels_registry.json", "pins": "freemodels_pins.json",
               "pinned": "freemodels_pinned.json"}
CLIENT_NAME = "ClaudeBridge"


class Stop(Exception):
    """A message for the user. It never holds a secret or a request body."""


class Refused(Stop):
    """FreeRouter answered with an error, so it did not do what was asked."""


class Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def decrypt(hex_blob: object) -> str | None:
    """PowerShell ConvertFrom-SecureString output: a DPAPI blob of UTF-16LE text."""
    if not isinstance(hex_blob, str) or not hex_blob:
        return None
    try:
        data = bytes.fromhex(hex_blob)
    except ValueError:
        return None
    blob_in = Blob(len(data), (ctypes.c_byte * len(data)).from_buffer_copy(data))
    blob_out = Blob()
    if not ctypes.WinDLL("crypt32").CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        return None
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData).decode("utf-16-le") or None
    except UnicodeDecodeError:
        return None
    finally:
        ctypes.WinDLL("kernel32").LocalFree(blob_out.pbData)


def read(path: Path) -> dict | None:
    """None when the file is missing. A damaged file stops the move rather than being left behind unnoticed."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise Stop(f"{path.name} cannot be read.") from None
    if not isinstance(data, dict):
        raise Stop(f"{path.name} does not hold what was expected.")
    return data


def collect(folder: Path) -> tuple[dict, list[str]]:
    """The body of the move without client_id, and notes on what stays behind."""
    saved = read(folder / "routers.json") or {}
    connections, notes = {}, []
    for provider_id, label in PROVIDERS.items():
        entry = saved.get(provider_id)
        if not isinstance(entry, dict):
            continue
        url = str(entry.get("url") or "").strip()
        parsed = urlparse(url)
        key = decrypt(entry.get("key"))
        if parsed.scheme in ("http", "https") and parsed.hostname and key and key.strip():
            connections[provider_id] = {"url": url, "key": key}
        else:
            notes.append(f"{label}: no usable address and key, so it and its routes are not moved.")
    if not connections:
        raise Stop("No usable provider connection is saved on this PC. Nothing was sent.")
    body: dict = {"connections": connections}
    login = read(folder / "freellmapi-admin.json")
    if login:
        password = decrypt(login.get("password"))
        if login.get("email") and password:
            body["admin_login"] = {"email": login["email"], "password": password}
        else:
            notes.append("The FreeLLMAPI dashboard login cannot be read and is not moved.")
    for name, file_name in STATE_FILES.items():
        data = read(folder / "freemodels" / file_name)
        if data is not None:
            body[name] = data
    return body, notes


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Router:
    def __init__(self, address: str) -> None:
        self.address = address
        # No proxy and no redirect: the keys go to the address typed and nowhere else.
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect,
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method: str, path: str, body: object = None) -> object:
        headers = {"X-FreeRouter-UI": "1", "Content-Type": "application/json"}
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.address + path, data=data, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=60) as response:
                answer = response.read()
        except urllib.error.HTTPError as error:
            try:
                message = str(json.loads(error.read())["error"]["message"])[:300]
            except (ValueError, KeyError, TypeError, OSError):
                message = "no explanation"
            raise Refused(f"FreeRouter answered {error.code}: {message}") from None
        except OSError:
            raise Stop("FreeRouter could not be reached, or the connection broke.") from None
        try:
            return json.loads(answer) if answer else None
        except ValueError:
            raise Stop("That address does not answer like FreeRouter.") from None


def choose_client(router: Router) -> str | None:
    """The chosen client key's ID, or None to make a new one."""
    rows = router.call("GET", "/api/clients")
    print("\nOpen conversations are filed under one client key. Use it in ClaudeBridge afterwards.")
    for number, row in enumerate(rows, 1):
        print(f"  {number}. {row['name']}")
    print(f"  n. Make a new one named {CLIENT_NAME}")
    while True:
        answer = input("Client key: ").strip().lower()
        if answer == "n":
            return None
        if answer.isdigit() and 1 <= int(answer) <= len(rows):
            return rows[int(answer) - 1]["id"]
        print("Type n or one of the numbers above, not a name or a key.")


def move(router: Router, body: dict, notes: list[str], replace: bool) -> None:
    if not replace and any(row["has_key"] for row in router.call("GET", "/api/connections")):
        raise Stop("FreeRouter already has saved keys. Run again with --replace to overwrite them.")
    client_id = choose_client(router)

    print("\nTo be moved:")
    print("  Providers: " + ", ".join(PROVIDERS[name] for name in body["connections"]))
    print(f"  FreeLLMAPI dashboard login: {'yes' if 'admin_login' in body else 'no'}")
    for name, label in (("registry", "Routing state"), ("pins", "Tool pins"), ("pinned", "Pinned models")):
        print(f"  {label}: {'yes' if name in body else 'none saved'}")
    for note in notes:
        print(f"  Note: {note}")
    if replace:
        print("  What FreeRouter already holds is overwritten.")
    if router.address.startswith("http://"):
        print("\nWarning: the keys and passwords cross the network over plain HTTP.")
    if input('Type "yes" to send: ').strip() != "yes":
        raise Stop("Nothing was sent.")

    new_key = None
    if client_id is None:
        row = router.call("POST", "/api/clients", {"name": CLIENT_NAME})
        client_id, new_key = row["id"], row["token"]
    try:
        result = router.call("POST", "/api/move", {**body, "client_id": client_id, "replace": replace})
    except Refused:
        if new_key:  # nothing was moved, so do not leave an unused key behind
            router.call("DELETE", f"/api/clients/{client_id}")
        raise
    except Stop:
        if new_key:
            print(f"The outcome is unknown. The new client key, shown once:\n{new_key}")
        raise
    print(f"\nMoved {len(result['connections'])} providers, {result['evidence']} route assignments, "
          f"{result['pins']} tool pins and {result['pinned']} pinned models.")
    if new_key:
        print(f"The new client key, shown only now:\n{new_key}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Move ClaudeBridge's FreeModels setup into FreeRouter.")
    parser.add_argument("--replace", action="store_true", help="overwrite what FreeRouter already holds")
    replace = parser.parse_args().replace
    if sys.platform != "win32":
        print("Run this on the Windows PC that has ClaudeBridge.")
        return 1
    try:
        body, notes = collect(Path(os.environ.get("BRIDGE_AUTH_DIR") or Path.home() / ".claude-bridge"))
        address = input("FreeRouter address (for example http://scutiserver1.local:29659): ").strip().rstrip("/")
        parsed = urlparse(address)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise Stop("Enter an address that starts with http:// or https://.")
        if parsed.scheme == "http":
            print("Plain HTTP: the password and keys can be read on the network.")
        router = Router(address)
        router.call("POST", "/api/auth/login", {"password": getpass.getpass("FreeRouter admin password: ")})
        try:
            move(router, body, notes, replace)
        finally:
            try:
                router.call("POST", "/api/auth/logout")
            except Stop:
                print("Could not sign out; the session ends by itself.")
    except Stop as error:
        print(error)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.")
        return 1
    except Exception as error:  # a traceback could quote a secret
        print(f"Failed: {type(error).__name__}.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
