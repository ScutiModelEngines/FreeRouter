"""Removes what some free models or providers put before every tool input string: a `<value#hex>` tag or a newline."""
from __future__ import annotations

import re

# Only at the start of a JSON string value, so the same text inside a file body stays.
# shortcut: a tag escaped as \u003c is not removed; add it if a provider sends that form.
_TAG = re.compile(r'([:\[,]\s*")(?:<value#[0-9a-f]{4,64}>)+')
# The end of a fragment that the next one could complete into a tag.
_OPEN = re.compile(r'[:\[,]\s*(?:"(?:<value#[0-9a-f]{4,64}>)*'
                   r'(?:<(?:v(?:a(?:l(?:u(?:e(?:#[0-9a-f]{0,64})?)?)?)?)?)?)?)?\Z')


class ArgumentCleaner:
    """Cleans the argument fragments of one tool call as they stream."""

    __slots__ = ("_held",)

    def __init__(self) -> None:
        self._held = ""

    def feed(self, fragment: str) -> str:
        text = _TAG.sub(r"\1", self._held + fragment)
        tail = _OPEN.search(text)
        cut = tail.start() if tail else len(text)
        self._held = text[cut:]
        return text[:cut]

    def flush(self) -> str:
        held, self._held = self._held, ""
        return held


class NewlineCleaner:
    """Removes the newline that a provider leaves before each input when it reads Qwen's `<parameter=...>` lines.

    The first text input decides for the whole call, so an edit that really starts with a newline stays as it is.
    """

    __slots__ = ("_affected", "_depth", "_in_string", "_escaped", "_after_colon", "_start")

    def __init__(self) -> None:
        self._affected: bool | None = None  # None until the first text input
        self._depth = 0
        self._in_string = self._escaped = self._after_colon = False
        self._start: str | None = None  # the first characters of an input, until they can be judged

    def feed(self, fragment: str) -> str:
        if self._affected is False:
            return fragment
        return "".join(map(self._next, fragment))

    def flush(self) -> str:
        held, self._start = self._start or "", None
        return held

    def _next(self, char: str) -> str:
        if self._start is not None:
            self._start += char
            return "" if self._start == "\\" else self._judge()
        if self._in_string:
            if self._escaped:
                self._escaped = False
            elif char == "\\":
                self._escaped = True
            elif char == '"':
                self._in_string = self._after_colon = False
        elif char == '"':
            self._in_string = True
            if self._depth == 1 and self._after_colon:
                self._start = ""
        elif not char.isspace():
            self._depth += (char in "{[") - (char in "}]")
            self._after_colon = char == ":"
        return char

    def _judge(self) -> str:
        start = self.flush()
        newline = start == "\\n"
        if self._affected is None:
            self._affected = newline
        self._in_string = start != '"'
        return "" if newline and self._affected else start
