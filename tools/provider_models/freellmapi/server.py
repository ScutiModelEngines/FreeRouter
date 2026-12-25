"""FreeLLMAPI's dashboard API."""
import getpass
import json
import os
import re
import time
import urllib.error
import urllib.request

from .. import dotenv
from .files import ROOT

URL = os.environ.get("FREELLMAPI_URL", "http://scutiserver1.local:29652").rstrip("/")


def call(method: str, path: str, token: str = "", body: dict | None = None, timeout: int = 30):
    """Send one JSON request, waiting out the server's rate limit."""
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(URL + path, data, headers, method=method)
    while True:
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            detail = error.read().decode()
            busy = re.search(r"requests per minute\. Retry in (\d+)", detail)  # the whole server is busy
            # Any other login 429 is a 15 minute lockout: report it, do not wait.
            if error.code != 429 or not (busy or token):
                raise RuntimeError(f"{method} {path}: {error.code} {detail}") from None
            wait = int(busy[1]) + 1 if busy else int(error.headers.get("Retry-After") or 5)
            print(f"server rate limit, waiting {wait}s")
            time.sleep(wait)


def login() -> str:
    credentials = {"email": dotenv.value(ROOT / ".env", "DASHBOARD_EMAIL") or input("Dashboard email: "),
                   "password": dotenv.value(ROOT / ".env", "DASHBOARD_PASSWORD") or getpass.getpass("Password: ")}
    return call("POST", "/api/auth/login", body=credentials)["token"]
