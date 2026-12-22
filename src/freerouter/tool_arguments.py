"""Removes the `<value#hex>` tag that some free models put before every tool input string."""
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
