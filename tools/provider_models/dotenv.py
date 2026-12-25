"""Read one setting. No value is printed."""
import os
from pathlib import Path


def parse(text: str, name: str) -> str:
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        if key.strip().removeprefix("export ").strip() == name:
            return value.strip().strip("\"'")
    return ""


def value(path: Path, name: str) -> str:
    """The process environment wins over the file."""
    if name in os.environ:
        return os.environ[name]
    try:
        return parse(path.read_text(encoding="utf-8-sig"), name)
    except OSError:
        return ""
