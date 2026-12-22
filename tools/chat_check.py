"""Send one short real chat through FreeRouter and say which provider and model answered.

Usage: python tools/chat_check.py [--url http://scutiserver1.local:29659] [--tier light]

Takes the client key from FREEROUTER_CLIENT_KEY in ../.env.client, or asks for it (hidden); never prints it. Sends
three small requests with a made-up question: a plain answer, a streamed tool call, and the answer that uses the
tool's result. Standard library only.
"""
from __future__ import annotations

import argparse
import getpass
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

TOOL = {"name": "get_weather", "description": "Get the current weather of a city.",
        "input_schema": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}
TIERS = ("light", "standard", "heavy", "extreme")


KEY_FILE = Path(__file__).resolve().parents[1] / ".env.client"


def saved_key(path: Path = KEY_FILE) -> str:
    """Empty when the file or the line is missing."""
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError):
        return ""
    for line in lines:
        name, _, value = line.partition("=")
        if name.strip() == "FREEROUTER_CLIENT_KEY":
            return value.strip().strip("\"'")
    return ""


class Failed(Exception):
    """A message for the user. It never holds the key."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # a redirect could carry the key to another address


class Router:
    def __init__(self, url: str, key: str) -> None:
        self._url = url.rstrip("/")
        self._session = f"chat-check-{uuid.uuid4().hex}"
        self._headers = {"authorization": f"Bearer {key}", "content-type": "application/json",
                         "x-claude-code-session-id": self._session}
        self._open = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect).open

    def call(self, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        try:
            return self._open(urllib.request.Request(self._url + path, data, self._headers), timeout=300)
        except urllib.error.HTTPError as error:
            try:
                text = json.load(error)["error"]["message"]
            except (ValueError, KeyError, TypeError):
                text = "no reason given"
            raise Failed(f"FreeRouter answered {error.code}: {text}") from None
        except (OSError, ValueError) as error:
            raise Failed(f"FreeRouter did not answer: {type(error).__name__}") from None

    def json(self, path: str, body: dict | None = None) -> dict:
        with self.call(path, body) as answer:
            return json.load(answer)

    def route(self) -> str:
        route = self.json(f"/v1/route?session={self._session}").get("route") or {}
        return f"{route.get('source') or route.get('router') or '?'}, {route.get('model', '?')}"


def read_stream(answer) -> list[dict]:
    """The content blocks of an Anthropic event stream."""
    blocks, done = {}, False
    for line in answer:
        if not line.startswith(b"data:"):
            continue
        event = json.loads(line[5:])
        kind = event.get("type")
        if kind == "error":
            raise Failed(f"The stream ended with an error: {event['error'].get('message')}")
        if kind == "content_block_start":
            blocks[event["index"]] = {**event["content_block"], "json": ""}
        elif kind == "content_block_delta":
            block, delta = blocks[event["index"]], event["delta"]
            if delta["type"] == "text_delta":
                block["text"] = block.get("text", "") + delta["text"]
            elif delta["type"] == "input_json_delta":
                block["json"] += delta["partial_json"]
        done = done or kind == "message_stop"
    if not done:
        raise Failed("The stream stopped before the answer was complete.")
    content = []
    for _, block in sorted(blocks.items()):
        partial = block.pop("json")
        if block["type"] == "tool_use" and partial:
            block["input"] = json.loads(partial)
        content.append(block)
    return content


def text_of(content: list[dict]) -> str:
    return " ".join(block["text"] for block in content if block["type"] == "text").strip()


def check(router: Router, tier: str) -> None:
    models = {row["id"]: row for row in router.json("/v1/models")["data"]}
    ready = [name for name in TIERS if models.get(f"freemodels-{name}", {}).get("available")]
    print(f"Tiers ready: {', '.join(ready) or 'none'}")
    if tier not in ready:
        raise Failed(f"The {tier} tier has no ready route. Pick another with --tier, or run a benchmark.")
    base = {"model": f"freemodels-{tier}", "max_tokens": 1024}

    def step(name: str, run) -> list[dict]:
        started = time.monotonic()
        content = run()
        print(f"\n{name}: {time.monotonic() - started:.1f} s, {router.route()}")
        return content

    plain = step("1. Plain answer", lambda: router.json("/v1/messages", {
        **base, "messages": [{"role": "user", "content": "Reply with one short sentence: what is a router?"}]})["content"])
    if not text_of(plain):
        raise Failed("The answer holds no text.")
    print(f"   {text_of(plain)[:300]}")

    messages = [{"role": "user", "content": "Use the tool to get the weather in Manila, then tell me in one sentence."}]

    def tool_call() -> list[dict]:
        with router.call("/v1/messages", {**base, "stream": True, "tools": [TOOL], "messages": messages}) as answer:
            return read_stream(answer)

    asked = step("2. Streamed tool call", tool_call)
    call = next((block for block in asked if block["type"] == "tool_use"), None)
    if call is None:
        raise Failed(f"The model answered without calling the tool: {text_of(asked)[:200]}")
    print(f"   {call['name']} {json.dumps(call['input'])}")

    messages += [{"role": "assistant", "content": asked}, {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": call["id"], "content": "31 degrees Celsius, light rain"}]}]
    final = step("3. Answer from the tool result", lambda: router.json(
        "/v1/messages", {**base, "tools": [TOOL], "messages": messages})["content"])
    if not text_of(final):
        raise Failed("The last answer holds no text.")
    print(f"   {text_of(final)[:300]}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Send one short real chat through FreeRouter.")
    parser.add_argument("--url", default="http://scutiserver1.local:29659")
    parser.add_argument("--tier", choices=TIERS, default="light")
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="replace")
    key = saved_key()
    print("Using the client key saved in .env.client." if key else "No client key saved in .env.client.")
    key = key or getpass.getpass("FreeRouter client key (hidden): ").strip()
    if not key.isascii() or not key.isprintable() or not key:
        print("That is not a client key.")
        return 1
    try:
        check(Router(args.url, key), args.tier)
    except (Failed, KeyboardInterrupt) as error:
        print(f"\nFAILED: {error or 'stopped'}")
        return 1
    except (KeyError, TypeError, ValueError, OSError) as error:
        print(f"\nFAILED: FreeRouter's answer was not what was expected ({type(error).__name__}).")
        return 1
    print("\nOK: the chat works.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
