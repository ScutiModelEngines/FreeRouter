"""The shape of the saved routing state."""
from __future__ import annotations

from .model import TIERS, _key_fields, _MAX_HISTORY, _number


def _empty_state() -> dict:
    return {"version": 1, "evidence": {}, "local": {}, "imported": {}, "cooldowns": {}, "windows": {}}


def _normalise_state(raw: object) -> dict:
    state = _empty_state()
    if not isinstance(raw, dict):
        return state
    evidence = raw.get("evidence")
    if isinstance(evidence, dict):
        for key_id, item in evidence.items():
            fields = _key_fields(key_id)
            if not fields or not isinstance(item, dict):
                continue
            until = _number(item.get("free_verified_until"), non_negative=False)
            tier = item.get("tier")
            fingerprint = item.get("connection_fingerprint")
            if (until is None or tier not in TIERS
                    or not isinstance(fingerprint, str) or not fingerprint):
                continue
            state["evidence"][key_id] = {
                "router": fields[0], "model_id": fields[1], "upstream_id": fields[2],
                "tier": tier, "connection_fingerprint": fingerprint,
                "free_verified_until": float(until), "assumed": item.get("assumed") is True,
                "imported": item.get("imported") is True,
            }
    local = raw.get("local")
    if isinstance(local, dict):
        for key_id, history in local.items():
            if not _key_fields(key_id) or not isinstance(history, list):
                continue
            kept = []
            for item in history[-_MAX_HISTORY:]:
                if not isinstance(item, dict) or item.get("kind") not in ("probe", "chat", "timeout", "learning", "import"):
                    continue
                at = _number(item.get("at"), non_negative=False)
                if at is None or not isinstance(item.get("passed"), bool):
                    continue
                kept.append({
                    "kind": item["kind"], "passed": item["passed"],
                    "first_ms": _number(item.get("first_ms")),
                    "total_ms": _number(item.get("total_ms")), "at": float(at),
                    **({"tps": tps} if (tps := _number(item.get("tps"))) else {}),
                })
            if kept:
                state["local"][key_id] = kept
    imported = raw.get("imported")
    if isinstance(imported, dict):
        for key_id, item in imported.items():
            fields = _key_fields(key_id)
            if not fields or not isinstance(item, dict):
                continue
            tested_at = _number(item.get("tested_at"), non_negative=False)
            imported_at = _number(item.get("imported_at"), non_negative=False)
            if tested_at is None or imported_at is None:
                continue
            tier = item.get("tier")
            state["imported"][key_id] = {
                "router": fields[0], "model_id": fields[1], "upstream_id": fields[2],
                "source": item.get("source") if isinstance(item.get("source"), str) else fields[0],
                "tier": tier if tier in TIERS else None,
                "status": item.get("status") if isinstance(item.get("status"), str) else "",
                "tools": item.get("tools") if item.get("tools") in ("yes", "no") else None,
                "free": item.get("free") if item.get("free") in ("yes", "likely", "no", "unknown") else None,
                "seconds": _number(item.get("seconds")),
                "tested_at": float(tested_at), "imported_at": float(imported_at),
            }
    cooldowns = raw.get("cooldowns")
    if isinstance(cooldowns, dict):
        for scope, until in cooldowns.items():
            if not isinstance(scope, str) or not scope:
                continue
            number = _number(until, non_negative=False)
            if number is not None:
                state["cooldowns"][scope] = float(number)
    windows = raw.get("windows")
    if isinstance(windows, dict):
        for name, tokens in windows.items():
            number = _number(tokens)
            if isinstance(name, str) and name and number is not None and number > 0:
                state["windows"][name] = int(number)
    return state


def load_state(raw: object) -> dict:
    """A routing state from outside the data folder, checked. Raises ValueError rather than give an empty one."""
    if (not isinstance(raw, dict) or raw.get("version") != 1
            or any(not isinstance(raw.get(name, {}), dict) for name in _empty_state() if name != "version")):
        raise ValueError("The routing state is malformed.")
    return _normalise_state(raw)
