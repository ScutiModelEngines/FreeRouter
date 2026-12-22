"""Switch a disabled FreeLLMAPI model on with the saved dashboard login.

The password is never returned, logged or put in an error message.
"""
from __future__ import annotations

import asyncio

import httpx

from .errors import RouterError
from .sources import SourceStore

_TIMEOUT = 20.0


async def enable_model(base_url: str, request_name: str, sources: SourceStore, *,
                       transport: httpx.AsyncBaseTransport | None = None) -> str:
    """Switch the FreeLLMAPI model with this request name on. Returns "enabled" or "already enabled".

    One login per call; a 429 on login is a 15 minute lockout at FreeLLMAPI, so it is never retried.
    """
    login = await asyncio.to_thread(sources.login)
    if login is None:
        raise RouterError(409, "Save the FreeLLMAPI dashboard login first.")
    async with httpx.AsyncClient(transport=transport, timeout=_TIMEOUT, follow_redirects=False,
                                 trust_env=False) as client:
        try:
            response = await client.post(f"{base_url}/api/auth/login",
                                         json={"email": login[0], "password": login[1]})
            if response.status_code == 429:
                raise RouterError(429, "FreeLLMAPI locked the login for a while. Try again later.")
            if response.status_code != 200:
                raise RouterError(502, "FreeLLMAPI refused the dashboard login.")
            headers = {"Authorization": f"Bearer {response.json()['token']}"}
            models = (await client.get(f"{base_url}/api/models", headers=headers)).json()
            match = next((m for m in models if isinstance(m, dict)
                          and (m.get("qualifiedModelId") or m.get("modelId")) == request_name), None)
            if match is None:
                raise RouterError(404, "FreeLLMAPI does not list this model.")
            if match.get("enabled"):
                return "already enabled"
            patched = await client.patch(f"{base_url}/api/models/{match['id']}", headers=headers,
                                         json={"enabled": True})
            if patched.status_code >= 300:
                raise RouterError(502, "FreeLLMAPI refused to enable the model.")
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise RouterError(502, "FreeLLMAPI did not answer as expected.") from None
    return "enabled"
