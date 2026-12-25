"""tools/provider_models/omniroute: which models a combo gets, and in what order."""
from datetime import datetime, timezone

import pytest
from provider_models import console
from provider_models.omniroute import catalog, files, push, report, server

HEAVY = [{"id": i, "combo": "heavy", "score": "80"} for i in ("agent", "talker")]
AGENT = {"id": "agent", "status": "ok", "seconds": "1", "tools": "yes"}


def ids(rows):
    return [(r["id"], r["combo"]) for r in rows]


def test_a_model_that_calls_no_tool_goes_to_chats():
    log = [AGENT, {"id": "talker", "status": "ok", "seconds": "1", "tools": "no"}]
    assert ids(push.working_only(HEAVY, log)) == [("agent", "heavy"), ("talker", "chats")]
    assert ids(push.working_only(HEAVY, [{**AGENT, "tools": ""}])) == [("agent", "heavy")]  # a log without tool data


def test_a_limited_model_stays_where_it_was_but_a_dead_one_goes():
    limited = {"id": "talker", "status": "rate_limit", "seconds": "1", "tools": ""}
    assert ids(push.working_only(HEAVY, [AGENT, limited])) == [("agent", "heavy")]
    assert ids(push.working_only(HEAVY, [AGENT, limited], current={"chats": {"talker"}})) == [
        ("agent", "heavy"), ("talker", "chats")]
    assert ids(push.working_only(HEAVY, [AGENT, limited], current={"heavy": {"talker"}})) == [
        ("agent", "heavy"), ("talker", "heavy")]
    dead = {**limited, "status": "not_found"}
    assert ids(push.working_only(HEAVY, [AGENT, dead], current={"heavy": {"talker"}})) == [("agent", "heavy")]


def test_the_smartest_then_the_fastest_comes_first():
    rows = [{"id": i, "combo": c, "score": s} for i, c, s in
            [("slow", "light", "40"), ("dead", "light", "50"), ("fast", "light", "40"), ("best", "light", "45"),
             ("img", "image", "30")]]
    log = [{"id": i, "status": s, "seconds": n} for i, s, n in
           [("slow", "ok", "9.0"), ("dead", "timeout", "45.0"), ("fast", "ok", "1.0"), ("best", "ok", "5.0")]]
    kept = push.working_only(rows, log)
    assert [i for i, combo in ids(kept) if combo == "light"] == ["best", "fast", "slow"]
    assert ("img", "image") in ids(kept)
    assert ("img", "image") not in ids(push.working_only(rows, [*log, {"id": "img", "status": "invalid"}]))


def test_embeddings_keep_one_vector_size():
    rows = [{"id": i, "combo": "embeddings", "score": "0"} for i in ("same", "other")]
    log = [{"id": "same", "status": "ok", "seconds": "1", "detail": f"dim={push.EMBED_DIM}"},
           {"id": "other", "status": "ok", "seconds": "1", "detail": "dim=7"}]
    assert ids(push.working_only(rows, log)) == [("same", "embeddings")]


def test_a_combo_without_working_models_only_loses_unlisted_ones():
    saved = [{"name": f"combo/{n}", "models": m} for n, m in (("heavy", ["a", "gone"]), ("light", ["gone"]), ("chats", ["a"]))]
    groups = {}
    assert len(push.prune(groups, saved, {"a"})) == 2 and groups == {"heavy": ["a"]}


def test_rows_group_by_combo_and_an_unknown_name_is_refused():
    assert push.plan([{"id": "old", "combo": "speech"}]) == {}
    assert push.plan([{"id": i, "combo": c} for i, c in (("a", "light"), ("b", ""), ("c", "light"))]) == {"light": ["a", "c"]}
    with pytest.raises(ValueError):
        push.plan([{"id": "z", "combo": "huge"}])


@pytest.mark.parametrize("kind, model, combo", [
    ("chat", "typhoon/typhoon-ocr-v1.5", ""), ("chat", "naga-ac/rundiffusion/juggernaut-flux-lightning", "image"),
    ("chat", "x/wan-2.2-a14b-turbo", "video"), ("embedding", "jina-ai/jina-embeddings-v5", "embeddings"),
    ("rerank", "jina-ai/jina-reranker-v3.5", ""), ("audio", "openai/whisper-large-v3", "")])
def test_media_models_are_told_apart_by_kind_and_name(kind, model, combo):
    assert catalog.classify(kind, model)[0] == combo


@pytest.mark.parametrize("yes", [True, False])
def test_the_report_reorders_chat_combos_only_after_a_yes(tmp_path, monkeypatch, yes):
    now = datetime.now(timezone.utc).isoformat()
    models = ["a/bad", {"model": "a/new"}, "a/good"]
    combos = [{"id": "1", "name": "combo/heavy", "models": models, "strategy": "random"},
              {"id": "2", "name": "combo/image", "models": models}, {"id": "3", "name": "mine", "models": models}]
    logs = [{"status": status, "timestamp": now, "provider": "own", "model": model, "duration": 500}
            for model, status in (("good", 200), ("bad", 500)) for _ in range(20)]
    saved = []

    def call(method, path, key, body=None):
        if method == "PUT":
            saved.append((path, body))
        elif path.startswith("/api/combos"):
            return {"combos": combos, "total": 3}
        return logs if "call-logs" in path else {"data": [{"id": f"a/{m}", "owned_by": "own"} for m in ("bad", "new", "good")]}

    monkeypatch.setattr(server, "call", call)
    monkeypatch.setattr(server, "token", lambda: "key")
    monkeypatch.setattr(console, "confirm", lambda _: yes)
    monkeypatch.setattr(files, "TEST_PATH", tmp_path / "tests.csv")
    monkeypatch.setattr(files, "RELIABILITY_PATH", tmp_path / "reliability.csv")
    report.report()
    new = {"name": "combo/heavy", "models": ["a/good", {"model": "a/new"}, "a/bad"], "strategy": "random"}
    assert saved == ([("/api/combos/1", new)] if yes else [])
