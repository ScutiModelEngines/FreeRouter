"""The moved wire code: chat stream, cooldowns and limit detection."""
import json

import pytest

from freerouter.limits import DEFAULT_COOLDOWN, MAX_COOLDOWN, cooldown_until, is_exhaustion
from freerouter.protocol import ChatStream, to_chat

NOW = 2_000_000_000.0


def test_stream_ignores_empty_choices_before_tool_call():
    stream = ChatStream("m", new_tool_id=lambda call_id: call_id)
    stream.feed({"id": "x", "choices": [], "usage": None})
    stream.feed({"choices": [{"index": 0, "finish_reason": "tool_calls", "delta": {
        "role": "assistant", "tool_calls": [{"index": 0, "id": "call_1", "type": "function",
                                             "function": {"name": "probe", "arguments": "{}"}}]}}]})
    stream.finish()
    result = stream.result()
    assert result["stop_reason"] == "tool_use"
    assert result["content"][0]["name"] == "probe"


@pytest.mark.parametrize("headers, body, wait", [
    ({}, {}, DEFAULT_COOLDOWN),
    ({"retry-after": "20"}, {}, 20),
    ({"retry-after": "1h30m"}, {"error": {"retry_after_ms": 5000}}, 5400),  # the longest wins
    ({}, {"error": {"reset_at": NOW + 60}}, 60),
    ({"retry-after": str(MAX_COOLDOWN + 1)}, {}, DEFAULT_COOLDOWN),  # implausible values are ignored
])
def test_cooldown_until(headers, body, wait):
    assert cooldown_until(headers, body, NOW) == pytest.approx(NOW + wait)


@pytest.mark.parametrize("status, body, expected", [
    (429, None, True),
    (402, None, True),
    (400, {"error": {"code": "insufficient_quota"}}, True),
    (400, {"error": {"code": "invalid_request", "message": "quota"}}, False),  # free text does not count
    (500, None, False),
])
def test_is_exhaustion(status, body, expected):
    assert is_exhaustion(status, body) is expected


def test_old_tool_ids_thinking_and_documents_no_longer_fail_a_request():
    payload = to_chat({"messages": [
        {"role": "assistant", "content": [{"type": "thinking", "thinking": "hm", "signature": "s"}]},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "toolu_old", "name": "look", "input": {}}]},
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "toolu_old", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "QUJD"}}]},
            {"type": "document", "source": {"type": "text", "data": "the note"}},
            {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": "QUJD"}}]},
    ]}, model_id="m", upstream_tool_ids={})
    messages = payload["messages"]
    assert [message["role"] for message in messages] == ["assistant", "tool", "user"]
    assert messages[0]["tool_calls"][0]["id"] == messages[1]["tool_call_id"] == "toolu_old"
    text = json.dumps(messages)
    assert "data:image/png;base64,QUJD" in text and "the note" in text and "document not supported" in text
    assert "hm" not in text


def tool_input(raw: str, size: int) -> dict:
    """The input after the stream, sent in fragments of `size`; both forms of the answer must agree."""
    stream = ChatStream("freemodels-standard", new_tool_id=lambda _: "toolu_1")
    events = []
    for start in range(0, len(raw), size):
        call = {"index": 0, "function": {"arguments": raw[start:start + size]}}
        if not start:
            call = {**call, "id": "c1", "function": {**call["function"], "name": "Bash"}}
        events += stream.feed({"choices": [{"delta": {"tool_calls": [call]}}]})
    events += stream.feed({"choices": [{"delta": {}, "finish_reason": "tool_calls"}]})
    events += stream.finish()
    result = stream.result()["content"][0]["input"]
    sent = "".join(e["delta"]["partial_json"] for e in events if e.get("delta", {}).get("type") == "input_json_delta")
    assert json.loads(sent) == result
    return result


@pytest.mark.parametrize("size", [1, 7, 1000])
def test_value_tags_are_removed_from_tool_inputs(size):
    tag = "<value#5df1d3bf>"
    raw = json.dumps({"command": tag + "ls", "list": [tag + "a", "b <value#5df1d3bf>"],
                      "text": 'x = {"k": "<value#5df1d3bf>"}', "n": 1})
    clean = {"command": "ls", "list": ["a", "b <value#5df1d3bf>"], "text": 'x = {"k": "<value#5df1d3bf>"}', "n": 1}
    assert tool_input(raw, size) == clean


@pytest.mark.parametrize("size", [1, 2, 7, 1000])
@pytest.mark.parametrize("given, clean", [
    ({"n": 1, "path": "\na.py", "old": "\n\n  x", "new": "\n", "edits": [{"old": "\ny"}]},  # one per input, none inside
     {"n": 1, "path": "a.py", "old": "\n  x", "new": "", "edits": [{"old": "\ny"}]}),
    ({"path": "\n<value#5df1d3bf>", "old": '"\n: "\\'}, {"path": "<value#5df1d3bf>", "old": '"\n: "\\'}),
    ({"path": "a.py", "old": "\nx"}, {"path": "a.py", "old": "\nx"}),  # a real newline stays
    ({"path": "", "old": "\nx", "tab": "\tx"}, {"path": "", "old": "\nx", "tab": "\tx"}),
    ({"path": "\\n", "old": "\nx"}, {"path": "\\n", "old": "\nx"})])  # a backslash and an n are text
def test_a_newline_before_every_tool_input_is_removed(size, given, clean):
    assert tool_input(json.dumps(given), size) == clean
