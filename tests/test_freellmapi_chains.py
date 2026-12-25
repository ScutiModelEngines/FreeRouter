"""tools/provider_models/freellmapi: which models a chain gets, in what order, and what is switched off."""
from datetime import datetime, timezone

import pytest
from provider_models import console
from provider_models.freellmapi import chains, discovery, files, model_tests, models, report, server, stats, switches

NAMES = ["slow", "fast", "talker", "dead", "off", "paid"]
LIVE = {str(i): {"id": i, "modelId": m, "enabled": m != "off", "platform": "p", "keyLabel": ""} for i, m in enumerate(NAMES, 1)}
ROWS = [{"id": i, "modelId": m["modelId"], "combo": "heavy", "score": "80"} for i, m in LIVE.items()]
LOG = [{"id": i, "status": s, "tools": t, "seconds": n, "free": f} for i, s, t, n, f in
       [("slow", "ok", "yes", "9", "yes"), ("fast", "ok", "yes", "1", "yes"), ("talker", "ok", "no", "1", "yes"),
        ("dead", "timeout", "", "45", "yes"), ("off", "ok", "yes", "1", "yes"), ("paid", "ok", "yes", "1", "no")]]


def test_a_chain_holds_working_models_the_fastest_first():
    assert chains.select(ROWS, LIVE, LOG) == {"heavy": [2, 1], "chats": [3]}
    assert chains.select(ROWS, LIVE, []) == {"heavy": [1, 2, 3, 4, 6]}
    assert chains.select(ROWS, LIVE, LOG, {"p"}) == {}


def test_a_model_already_in_a_chain_survives_a_timeout_but_not_a_price():
    assert chains.select(ROWS, LIVE, LOG, current={"heavy": {4, 6}, "chats": {2}}) == {"heavy": [2, 1, 4], "chats": [3]}
    busy = [{**r, "status": "rate_limit", "tools": ""} if r["id"] == "talker" else r for r in LOG]
    assert chains.select(ROWS, LIVE, busy, current={"chats": {3}})["chats"] == [3]


def test_paid_and_missing_models_go_off_and_working_ones_come_back():
    live = [{"modelId": m, "enabled": e, "platform": "p"} for m, e in
            [("paid", True), ("busy", True), ("gone", True), ("back", False), ("talk", True)]]
    log = [{"id": "paid", "status": "ok", "free": "no"}, {"id": "busy", "status": "rate_limit", "free": "yes"},
           {"id": "gone", "status": "not_found", "free": "unknown"}, {"id": "back", "status": "ok", "free": "likely"},
           {"id": "talk", "status": "ok", "free": "yes", "tools": "no"}]
    assert [(m["modelId"], on) for m, on, _ in switches.plan(live, log)] == [("paid", False), ("gone", False), ("back", True)]
    off = switches.plan([{"modelId": "x", "enabled": True, "platform": "bad"}], [], {"bad"})
    assert [(m["modelId"], on) for m, on, _ in off] == [("x", False)]
    assert models.source_of({"platform": "custom", "keyLabel": "host"}) == "host"


def test_only_new_models_without_a_price_are_added():
    found = [{"id": "a", "isFree": True, "priceNote": "free"}, {"id": "b"}, {"id": "c", "priceNote": "$1/M"},
             {"id": "d", "registered": True}]
    assert discovery.new_models(found) == ["a", "b"] and discovery.new_models(found, {"a"}) == ["b"]


def test_only_edited_cells_are_sent():
    live = {"sizeLabel": "Medium", "intelligenceRank": 77, "speedRank": 10, "rpmLimit": 30,
            "rpdLimit": None, "tpmLimit": None, "tpdLimit": None, "enabled": True}
    row = {"sizeLabel": "Medium", "intelligenceRank": "77", "speedRank": "", "rpmLimit": "30",
           "rpdLimit": "", "tpmLimit": "", "tpdLimit": "", "enabled": "TRUE"}
    assert stats.changes(row, live) == {}
    row.update(speedRank="5", rpmLimit="", enabled="false", sizeLabel="Large")
    assert stats.changes(row, live) == {"sizeLabel": "Large", "speedRank": 5, "rpmLimit": None, "enabled": False}


def test_models_switched_on_for_a_test_that_stopped_are_switched_off_again(tmp_path, monkeypatch):
    sent = []

    def call(method, path, token, body):
        sent.append((path, body))
        if path.endswith("/2"):
            raise RuntimeError("busy")
    monkeypatch.setattr(server, "call", call)
    monkeypatch.setattr(server, "login", lambda: "token")
    monkeypatch.setattr(files, "RETRY_PATH", tmp_path / "retry.csv")
    files.RETRY_PATH.write_text("1\n2")
    model_tests.restore()
    assert sent == [(f"/api/models/{i}", {"enabled": False}) for i in (1, 2)]
    assert files.RETRY_PATH.read_text() == "2"  # the next test tries this one again


@pytest.mark.parametrize("yes", [True, False])
def test_the_report_reorders_a_chain_only_after_a_yes_and_keeps_every_model(tmp_path, monkeypatch, yes):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    live = [{"id": i, "platform": "p", "modelId": m, "enabled": True} for i, m in enumerate(["glm-5", "glm-5-new", "glm-5.2"], 1)]
    requests = [{"id": f"{m}{n}", "requestType": "chat", "createdAt": now, "platform": "p", "modelId": m, "keyLabel": "",
                 "clientUserAgent": None, "status": status, "latencyMs": 500, "outputTokens": 5}
                for m, status in (("glm-5", "error"), ("glm-5.2", "success")) for n in range(20)]
    chain = [{"model_db_id": i, "model_id": str(i), "enabled": i != 2} for i in (1, 2, 3)]
    saved = []

    def call(method, path, token, body=None):
        if method == "PUT":
            saved.append((path, body))
        if "analytics" in path:
            return {"rows": requests if path.endswith("offset=0") else []}
        return {"/api/models": live, "/api/profiles": [{"id": 7, "name": "Heavy"}, {"id": 8, "name": "mine"}]}.get(path, chain)

    monkeypatch.setattr(server, "call", call)
    monkeypatch.setattr(server, "login", lambda: "token")
    monkeypatch.setattr(console, "confirm", lambda _: yes)
    monkeypatch.setattr(files, "TEST_PATH", tmp_path / "tests.csv")
    monkeypatch.setattr(files, "RELIABILITY_PATH", tmp_path / "reliability.csv")
    report.report()
    body = [{"modelDbId": i, "priority": n, "enabled": i != 2} for n, i in enumerate((3, 2, 1), 1)]
    assert saved == ([("/api/profiles/7/reorder", body)] if yes else [])
