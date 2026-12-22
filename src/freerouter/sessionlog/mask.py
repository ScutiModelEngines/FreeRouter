"""Best-effort masking of strings that look like keys or passwords."""
from __future__ import annotations

import re
from typing import Any

MASK = "[masked]"

_NAME = r"(?:password|passwd|secret(?:[_-]?(?:access[_-]?)?key)?|token|api[_-]?key)"
_SECRET_NAME = re.compile(_NAME + r"$", re.IGNORECASE)

_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----|\Z)",
    re.DOTALL)
_JWT = re.compile(r"(?<![A-Za-z0-9])eyJ[\w-]{4,}\.[\w-]{4,}\.[\w-]*")
_PREFIXED = re.compile(
    r"(?<![A-Za-z0-9])(?:(?:sk|rk|csk|nvapi|glpat|xox[abprs])-[\w-]{16,}"
    r"|(?:gsk|ghp|gho|ghu|ghs|ghr|github_pat|hf|r8)_\w{16,}|fr_[\w-]{32,}"
    r"|AIza[\w-]{30,}|AKIA[0-9A-Z]{16})")
_BEARER = re.compile(r"\b(bearer[ \t]+)[\w.~+/=-]{8,}", re.IGNORECASE)
# The value is quoted, or a bare word that is not code (a call, an index, a variable or a type name).
_ASSIGNMENT = re.compile(
    "(" + _NAME + r"""(?:\\?["'])?[ \t]*(?::=|=>|={1,3}|:)[ \t]*)"""
    r"""(?:(\\?["'])(?!\[masked\])(?:(?!\2)(?:\\.|[^\\\r\n]))++(?=\2)"""
    r"""|(?!(?:None|null|true|false|str|string)\b)(?!\$)(?>[^\s"'\\,;&<>(){}\[\]]{4,})(?![(\[]))""",
    re.IGNORECASE)


def _assigned(match: re.Match[str]) -> str:
    return match[1] + (match[2] or "") + MASK


def mask_text(text: str) -> str:
    if text.startswith("data:") and ";base64," in text[:100]:
        return text
    text = _PRIVATE_KEY.sub(MASK, text)
    text = _JWT.sub(MASK, text)
    text = _PREFIXED.sub(MASK, text)
    text = _BEARER.sub(r"\g<1>" + MASK, text)
    return _ASSIGNMENT.sub(_assigned, text)


def mask(value: Any) -> Any:
    """A masked copy of any JSON value; base64 data of images and documents is left as it is."""
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, list):
        return [mask(item) for item in value]
    if not isinstance(value, dict):
        return value
    base64 = value.get("type") == "base64"
    result = {}
    for name, item in value.items():
        if base64 and name == "data":
            result[name] = item
        elif isinstance(item, str) and item and isinstance(name, str) and _SECRET_NAME.search(name):
            result[name] = MASK
        else:
            result[name] = mask(item)
    return result
