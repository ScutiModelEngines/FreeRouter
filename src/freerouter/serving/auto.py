"""Picks the tier of a `freemodels-auto` request with the Light tier, as ClaudeBridge's Auto does."""
from __future__ import annotations

import asyncio
import json
import re
from collections import OrderedDict

from ..choices import AUTO_WORDS, public_id
from ..errors import RouterError
from .record import Trace
from .wire import AnthropicWire

PROMPT = "\n".join((
    "You choose the model for a coding assistant request. Answer with one word only.",
    "haiku: a lookup, a short question, a rename or another trivial step.",
    "sonnet: ordinary coding, a normal bug fix, tests, documentation.",
    "opus: architecture, hard debugging, a large change across files, or high risk.",
))
QUESTION = "Do not answer the request. Which model fits it: haiku, sonnet or opus? One word."
PROMPT_LIMIT = 4000  # characters of the request sent to the picking model
PICK_TIMEOUT = 20.0
MAX_PICKED = 256  # remembered picks, so tool loops do not ask again for the same prompt


def prompt_text(body: dict) -> str:
    """The newest user prompt text; "" when the messages hold only tool results."""
    messages = body.get("messages")
    if not isinstance(messages, list):
        return ""
    for message in reversed(messages):
        if not isinstance(message, dict) or message.get("role") != "user":
            continue
        content = message.get("content")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            text = "".join(block.get("text", "") for block in content
                           if isinstance(block, dict) and block.get("type") == "text")
        else:
            continue
        if text.strip():
            return text
    return ""


class AutoTier:
    def __init__(self, planner, relay) -> None:
        self._planner = planner
        self._relay = relay
        self._picked: OrderedDict[tuple[str, str], str] = OrderedDict()

    async def choice(self, body: dict, scope: str) -> str:
        """The tier that fits this request: a new prompt picks, a tool turn or slash command keeps its pick."""
        text = prompt_text(body)
        prompt = text[:PROMPT_LIMIT] if text and not text.startswith("/") else ""
        if prompt and (scope, prompt) in self._picked:
            self._picked.move_to_end((scope, prompt))
            return self._picked[scope, prompt]
        if not prompt:
            return next((tier for (item_scope, _), tier in reversed(self._picked.items()) if item_scope == scope),
                        "standard")
        tier = await self._ask(prompt) or "standard"
        if scope:
            self._picked[scope, prompt] = tier
            while len(self._picked) > MAX_PICKED:
                self._picked.popitem(last=False)
        return tier

    async def _ask(self, prompt: str) -> str | None:
        body = {"model": public_id("light"), "max_tokens": 8, "system": PROMPT,
                "messages": [{"role": "user", "content": f"<request>\n{prompt}\n</request>\n\n{QUESTION}"}]}
        trace = Trace(None, "", "")
        try:
            async with asyncio.timeout(PICK_TIMEOUT):
                turn = await self._planner.turn(body, "", trace, AnthropicWire(body))
                response = await self._relay.collect(turn)
            if response.status_code != 200:
                return None
            answer = json.loads(response.body)
        except (RouterError, TimeoutError, OSError, ValueError):
            return None
        text = "".join(block.get("text", "") for block in answer.get("content", [])
                       if isinstance(block, dict) and isinstance(block.get("text"), str))
        word = re.search(r"\b(haiku|sonnet|opus)\b", text, re.IGNORECASE)
        return AUTO_WORDS[word.group(1).lower()] if word else None
