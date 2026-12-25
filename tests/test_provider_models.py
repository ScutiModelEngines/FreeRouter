"""tools/provider_models: the rules OmniRoute and FreeLLMAPI share."""
from datetime import date

import pytest
from provider_models import dotenv, free, model_test, reliability, source_scores, sources, tiers

MODEL = {"model": "m", "tier": "light", "score": 40}
FAST, BAD = [(True, 1.0, 10)] * 20, [(True, 1.0, 10)] * 17 + [(False, 1.0, 0)] * 3


@pytest.mark.parametrize("samples, verdict", [
    (FAST, "reliable"), ([(True, 9.0, 10)] * 20, "unreliable"), (BAD, "unreliable"),
    (FAST[:19], "untested"), ([], "untested")])
def test_a_model_is_judged_by_success_and_speed(samples, verdict):
    assert reliability.judge(MODEL, samples, {})["verdict"] == verdict


def test_reorder_puts_reliable_first_and_keeps_every_entry():
    rows = {"bad": reliability.judge(MODEL, BAD, {}), "slow": reliability.judge(MODEL, [(True, 4.0, 1)] * 20, {}),
            "fast": reliability.judge(MODEL, FAST, {})}
    assert reliability.reorder(["bad", "new 1", "slow", "new 2", "fast"], rows.get) == [
        "fast", "slow", "new 1", "new 2", "bad"]


def test_prices_decide_what_is_free():
    assert free.price({"pricing": {"prompt": "0", "completion": "0.00"}}) == "yes"
    assert free.price({"pricing": {"prompt": "0", "output_video_per_second": "0.13"}}) == "no"
    assert free.price({"pricing": [{"price": "0.00000075", "conditions": {"min": 0}}]}) == "no"
    assert free.price({"pricing": {"prompt": "-1"}}) == "" == free.price({"id": "x"})
    assert free.verdict("a:free", "ok", "") == "likely" and free.verdict("a:free", "ok", "no") == "no"
    assert free.verdict("a", "no_credit", "yes") == "no" and free.verdict("a", "ok", "") == "unknown"


def test_scores_map_to_tiers():
    assert [tiers.chat_combo(s) for s in (98, 80, 60, 40, 22)] == ["extreme", "heavy", "standard", "light", ""]


def test_a_setting_is_read_from_the_file_and_the_environment_wins(tmp_path, monkeypatch):
    assert dotenv.parse('A=1\nKEY="test-value"\n', "KEY") == "test-value"
    assert dotenv.parse("export KEY=other\n", "KEY") == "other"
    assert dotenv.parse("# KEY=ignored\n", "KEY") == ""
    file = tmp_path / "settings"
    file.write_text("COMBO_TEST=file\n")
    assert dotenv.value(file, "COMBO_TEST") == "file" and dotenv.value(tmp_path / "none", "COMBO_TEST") == ""
    monkeypatch.setenv("COMBO_TEST", "environment")
    assert dotenv.value(file, "COMBO_TEST") == "environment"


def log(day, *statuses):
    return [{"id": f"{s}/m", "status": v, "tested_at": day} for s, v in zip(("good", "bad"), statuses)]


def test_a_source_is_disabled_after_two_bad_weeks_and_returns_after_a_good_test():
    one = sources.update([], log("2026-01-05", "ok", "timeout"), {})
    assert sources.disabled(sources.update(one, log("2026-01-06", "ok", "timeout"), {})) == set()  # the same week
    two = sources.update(one, log("2026-01-12", "ok", "timeout"), {})
    assert sources.disabled(one) == set() and sources.disabled(two) == {"bad"}
    assert sources.not_due(two, date(2026, 1, 19)) == {"bad"} and not sources.not_due(two, date(2026, 2, 9))
    assert sources.disabled(sources.update(two, log("2026-02-09", "ok", "ok"), {})) == set()


def test_use_gives_a_bonus_and_cooldown_replies_judge_nothing():
    used = sources.update([], log("2026-01-05", "ok", "timeout"), {"bad": 5})
    assert {r["source"]: r["score"] for r in used} == {"good": 100, "bad": 10}
    cold = [{"id": f"cold/{i}", "status": "bad_request", "tested_at": "2026-01-05", "detail": "(reset after 23h)"} for i in (1, 2)]
    assert [r["source"] for r in sources.update([], log("2026-01-05", "ok") + cold, {})] == ["good"]


def test_a_log_without_any_answer_scores_nothing(tmp_path):
    path = tmp_path / "sources.csv"
    with pytest.raises(ValueError):
        source_scores.rescore(path, log("2026-01-05", "timeout", "timeout"), dict)
    assert not path.exists()


def test_test_requests_and_their_replies():
    assert model_test.payload("a/b", "heavy", True)[1].count(b"report_ok") == 2
    assert model_test.payload("a/b", "rerank")[0] == "/v1/rerank"
    assert b"RIFF" in model_test.payload("a/b", "transcription")[1]
    assert model_test.verdict({"choices": [{"message": {"content": "OK"}}]})[0] == "ok"
    assert model_test.verdict({"choices": []})[0] == "empty"
    assert model_test.verdict({"error": {"message": "x"}})[0] == "error"


@pytest.mark.parametrize("retry, sent", [(model_test.RETRY, 1), (model_test.RETRY | {"timeout"}, 2)])
async def test_only_the_chosen_results_are_tried_again(tmp_path, monkeypatch, retry, sent):
    async def no_wait(_):
        pass
    monkeypatch.setattr(model_test.asyncio, "sleep", no_wait)
    asked = []

    def send(url, key, model):
        asked.append(model)
        return dict.fromkeys(model_test.FIELDS, "") | {"id": model, "status": "timeout"}
    counts = await model_test.run("", "", ["a/b"], tmp_path / "log.csv", send, retry=retry)
    assert len(asked) == sent and counts == {"timeout": 1}
