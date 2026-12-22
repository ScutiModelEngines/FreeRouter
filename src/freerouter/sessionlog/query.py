"""Blob coding and the read side of the record database. Blocking calls."""
from __future__ import annotations

import json
import sqlite3
import zlib
from typing import Any

DIGEST = 32  # bytes of one SHA-256 in a turn's message list
LABELS = ("good", "bad", "wrong_model")


def encode(value: Any) -> bytes:
    return json.dumps(value, separators=(",", ":")).encode("ascii")


def pack(value: Any) -> bytes:
    return zlib.compress(encode(value))


def unpack(data: bytes | None) -> Any:
    return None if data is None else json.loads(zlib.decompress(data))


def split(digests: bytes | None) -> list[bytes]:
    return [digests[i:i + DIGEST] for i in range(0, len(digests or b""), DIGEST)]


class Blobs:
    """Shared request parts, each read once per call."""

    def __init__(self, db: sqlite3.Connection) -> None:
        self._db = db
        self._seen: dict[bytes, Any] = {}

    def get(self, digest: bytes | None) -> Any:
        if digest is None:
            return None
        if digest not in self._seen:
            row = self._db.execute("SELECT data FROM blobs WHERE hash = ?", (digest,)).fetchone()
            self._seen[digest] = unpack(row[0]) if row else None
        return self._seen[digest]


def _session_row(db: sqlite3.Connection, row: sqlite3.Row) -> dict:
    models: dict[str, None] = {}
    labels = dict.fromkeys(LABELS, 0)
    turns = errors = 0
    for turn in db.execute("SELECT public_model, status, error, label FROM turns WHERE session = ? ORDER BY rowid",
                           (row["id"],)):
        turns += 1
        errors += turn["error"] is not None or turn["status"] >= 400
        models[turn["public_model"]] = None
        if turn["label"] in labels:
            labels[turn["label"]] += 1
    return {"id": row["id"], "client": row["client_id"], "session_id": row["session_id"],
            "started_at": row["started_at"], "last_at": row["last_at"], "turns": turns, "errors": errors,
            "models": list(models), "labels": labels}


def list_sessions(db: sqlite3.Connection, cursor: str | None, label: str | None, provider: str | None,
                  limit: int) -> dict:
    """Newest first. A cursor that does not parse starts from the top."""
    where, args = [], []
    if cursor:
        last_at, _, session = cursor.partition(":")
        try:
            args += [float(last_at), session]
            where.append("(last_at, id) < (?, ?)")
        except ValueError:
            pass
    if label:
        where.append("EXISTS (SELECT 1 FROM turns t WHERE t.session = s.id AND t.label = ?)")
        args.append(label)
    if provider:
        where.append("EXISTS (SELECT 1 FROM session_routers r WHERE r.session = s.id AND r.router = ?)")
        args.append(provider)
    sql = ("SELECT * FROM sessions s" + (" WHERE " + " AND ".join(where) if where else "")
           + " ORDER BY last_at DESC, id DESC LIMIT ?")
    rows = db.execute(sql, (*args, limit + 1)).fetchall()
    last = rows[limit - 1] if len(rows) > limit else None
    return {"sessions": [_session_row(db, row) for row in rows[:limit]],
            "next": f"{last['last_at']!r}:{last['id']}" if last else None}


def _turn_fields(turn: sqlite3.Row, response: Any) -> dict:
    return {"id": turn["id"], "at": turn["at"], "public_model": turn["public_model"], "status": turn["status"],
            "error": turn["error"], "attempts": json.loads(turn["attempts"]),
            "reported_model": turn["reported_model"], "first_ms": turn["first_ms"], "total_ms": turn["total_ms"],
            "usage": response.get("usage") if isinstance(response, dict) else None,
            "label": turn["label"], "note": turn["note"], "response": response}


def get_session(db: sqlite3.Connection, session_id: str) -> dict | None:
    row = db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None:
        return None
    blobs = Blobs(db)
    prefixes: set[int] = set()  # every message-list prefix an earlier turn already held
    items = []
    for turn in db.execute("SELECT * FROM turns WHERE session = ? ORDER BY rowid", (session_id,)):
        digests = split(turn["messages"])
        key = known = 0
        for index, digest in enumerate(digests):
            key = hash((key, digest))
            if key in prefixes:
                known = index + 1
            prefixes.add(key)
        tools = blobs.get(turn["tools"])
        items.append({**_turn_fields(turn, unpack(turn["response"])),
                      "new_messages": [blobs.get(digest) for digest in digests[known:]],
                      "system": blobs.get(turn["system"]),
                      "tools": [tool["name"] for tool in tools or []
                                if isinstance(tool, dict) and isinstance(tool.get("name"), str)]})
    return {**_session_row(db, row), "items": items}


def export_turn(db: sqlite3.Connection, turn_id: str) -> str | None:
    """One turn with its full request and response, as a JSON line."""
    turn = db.execute("SELECT t.*, s.client_id, s.session_id FROM turns t JOIN sessions s ON s.id = t.session "
                      "WHERE t.id = ?", (turn_id,)).fetchone()
    if turn is None:
        return None
    blobs = Blobs(db)
    request = unpack(turn["request"])
    if request is not None:
        for name in ("system", "tools"):
            if turn[name] is not None:
                request[name] = blobs.get(turn[name])
        if turn["messages"] is not None:
            request["messages"] = [blobs.get(digest) for digest in split(turn["messages"])]
    line = {"session": turn["session"], "client": turn["client_id"], "session_id": turn["session_id"],
            **_turn_fields(turn, unpack(turn["response"])), "request": request}
    return json.dumps(line, separators=(",", ":")) + "\n"
