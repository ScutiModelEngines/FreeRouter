"""One answer request, in the Anthropic format, as the record store takes it."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Attempt:
    router: str
    model_id: str
    upstream_id: str
    outcome: str  # answered | timeout | rate_limited | rejected | error | superseded
    ms: float


@dataclass
class TurnRecord:
    client_id: str
    session_id: str
    at: float  # epoch seconds
    public_model: str
    request: dict | None
    response: dict | None
    status: int  # 499 when the client left
    error: str | None
    attempts: list[Attempt]
    reported_model: str | None
    first_ms: float | None
    total_ms: float
    kept: bool = True  # False: counted for Analysis, but in no session
