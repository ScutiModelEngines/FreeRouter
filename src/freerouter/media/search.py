"""One form of web search in front of the providers' own field names."""
from __future__ import annotations

import json
from typing import Any

from ..errors import RouterError

MAX_RESULTS = 10


def check(fields: dict[str, Any]) -> None:
    if not isinstance(fields["query"], str) or not fields["query"].strip():
        raise RouterError(400, "query must be text.", final=True)
    count = fields.setdefault("max_results", 5)
    if type(count) is not int or not 1 <= count <= MAX_RESULTS:
        raise RouterError(400, f"max_results must be a number from 1 to {MAX_RESULTS}.", final=True)
    if fields.setdefault("topic", "general") not in ("general", "news"):
        raise RouterError(400, "topic must be general or news.", final=True)


def request(fields: dict[str, Any], router: str) -> dict[str, Any]:
    common = {"query": fields["query"], "max_results": fields["max_results"]}
    news = fields["topic"] == "news"
    if router == "omniroute":
        return {**common, "search_type": "news" if news else "web", "time_range": "day" if news else "any"}
    return {**common, "topic": fields["topic"]}


def answer(data: dict[str, Any], router: str) -> bytes:
    rows = data.get("results")
    found = [{"title": str(row.get("title") or ""), "url": row["url"],
              "snippet": str(row.get("snippet") or row.get("content") or "")}
             for row in (rows if isinstance(rows, list) else [])
             if isinstance(row, dict) and isinstance(row.get("url"), str) and row["url"]]
    if not found:  # 422, so the route does not rest: the query may simply have no hits
        raise RouterError(422, f"The {router} route found nothing.")
    return json.dumps({"results": found}).encode()
