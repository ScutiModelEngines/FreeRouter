"""The OpenAI formats: what a provider receives for them, and what the app gets back."""
import asyncio
import json

import httpx
import pytest
from test_serving import MODEL, Service, sse

from freerouter.openai import ResponsesWire

LOOK = {"name": "look", "description": "d", "parameters": {"type": "object", "properties": {"q": {"type": "string"}}}}
PIXEL = "data:image/png;base64,AAAA"


def call(name="look", *parts, call_id="up_1"):
    first, *rest = parts or ("",)
    head = {"index": 0, "id": call_id, "type": "function", "function": {"name": name, "arguments": first}}
    return sse({"content": "Hm. "}, {"tool_calls": [head]},
               *({"tool_calls": [{"index": 0, "function": {"arguments": part}}]} for part in rest), finish="tool_calls")


def frames(answer):
    data = [line[6:] for line in answer.text.splitlines() if line.startswith("data: ")]
    return [json.loads(line) for line in data if line != "[DONE]"], data[-1] == "[DONE]"


@pytest.fixture
async def service(tmp_path):
    made = Service(tmp_path)
    await made.qualify()
    made.answers["omni.invalid"] = lambda _: sse({"content": "he"}, {"content": "llo"})
    yield made
    await made.client.aclose()
    await made.http.aclose()


async def chat(service, messages=None, **fields):
    return await service.client.post("/v1/chat/completions", headers=service.headers(), json={
        "model": "freemodels-light", "messages": messages or [{"role": "user", "content": "hi"}], **fields})


async def respond(service, items="hi", **fields):
    return await service.client.post("/v1/responses", headers=service.headers(), json={
        "model": "freemodels-light", "input": items, **fields})


async def test_chat_answers_whole_and_streamed(service):
    whole = (await chat(service)).json()
    assert whole["object"] == "chat.completion" and whole["model"] == "freemodels-light"
    assert whole["choices"][0]["message"]["content"] == "hello" and whole["choices"][0]["finish_reason"] == "stop"
    assert whole["usage"]["total_tokens"] == 5
    chunks, done = frames(await chat(service, stream=True, stream_options={"include_usage": True}))
    assert done and "".join(c["choices"][0]["delta"].get("content", "") for c in chunks[:-1]) == "hello"
    assert chunks[-2]["choices"][0]["finish_reason"] == "stop"
    assert chunks[-1]["choices"] == [] and chunks[-1]["usage"]["prompt_tokens"] == 3


async def test_chat_request_reaches_the_provider_whole(service):
    asked = {"messages": [
        {"role": "developer", "content": "be brief"},
        {"role": "user", "content": [{"type": "text", "text": "see"}, {"type": "image_url", "image_url": {"url": PIXEL}}]},
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "a", "type": "function", "function": {"name": "look", "arguments": '{"q": "x"}'}},
            {"id": "b", "type": "function", "function": {"name": "look", "arguments": ""}}]},
        {"role": "tool", "tool_call_id": "a", "content": "one"},
        {"role": "tool", "tool_call_id": "b", "content": "two"}],
        "tools": [{"type": "function", "function": LOOK}], "tool_choice": "required", "parallel_tool_calls": False,
        "max_completion_tokens": 9, "stop": "END", "response_format": {"type": "json_object"}, "seed": 1}
    assert (await chat(service, **asked)).status_code == 200
    sent = service.asked[-1][1]
    assert [message["role"] for message in sent["messages"]] == ["system", "user", "assistant", "tool", "tool"]
    assert sent["messages"][1]["content"][1]["image_url"]["url"] == PIXEL
    assert [json.loads(c["function"]["arguments"]) for c in sent["messages"][2]["tool_calls"]] == [{"q": "x"}, {}]
    assert [message["content"] for message in sent["messages"][3:]] == ["one", "two"]
    assert sent["tools"][0]["function"] == LOOK and sent["tool_choice"] == "required"
    assert sent["parallel_tool_calls"] is False and sent["max_tokens"] == 9 and sent["stop"] == ["END"]
    assert sent["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize("parts", [('{"q"', ': "x"}'), ("",)])
async def test_chat_tool_call_goes_out_and_its_result_returns_to_the_same_route(service, parts):
    service.answers["omni.invalid"] = lambda _: call("look", *parts)
    tools = [{"type": "function", "function": LOOK}]
    chunks, _ = frames(await chat(service, stream=True, tools=tools))
    pieces = [p for c in chunks if c["choices"] for p in c["choices"][0]["delta"].get("tool_calls", [])]
    expected = {"q": "x"} if parts[0] else {}
    assert json.loads("".join(p["function"]["arguments"] for p in pieces)) == expected
    assert chunks[-1]["choices"][0]["finish_reason"] == "tool_calls"
    message = (await chat(service, tools=tools)).json()["choices"][0]["message"]
    assert message["content"] == "Hm. " and json.loads(message["tool_calls"][0]["function"]["arguments"]) == expected
    service.answers["omni.invalid"] = lambda _: sse({"content": "ok"})
    await chat(service, [{"role": "user", "content": "hi"}, message,
                         {"role": "tool", "tool_call_id": message["tool_calls"][0]["id"], "content": "r"}], tools=tools)
    assert service.asked[-1][1]["messages"][-1]["tool_call_id"] == "up_1"


async def test_responses_answers_whole_and_streamed(service):
    whole = (await respond(service)).json()
    assert whole["status"] == "completed" and whole["output"][0]["content"][0]["text"] == "hello"
    assert whole["usage"]["input_tokens"] == 3 and whole["store"] is False
    events, _ = frames(await respond(service, stream=True))
    assert [event["type"].removeprefix("response.") for event in events] == [
        "created", "in_progress", "output_item.added", "content_part.added", "output_text.delta", "output_text.delta",
        "output_text.done", "content_part.done", "output_item.done", "completed"]
    assert [event["sequence_number"] for event in events] == list(range(10))
    assert events[-1]["response"]["output"] == [events[-2]["item"]] and events[-1]["response"]["usage"]["total_tokens"] == 5
    service.answers["omni.invalid"] = lambda _: sse({"content": "cut"}, finish="length")
    events, _ = frames(await respond(service, stream=True))
    assert events[-1]["type"] == "response.incomplete"
    assert events[-1]["response"]["incomplete_details"] == {"reason": "max_output_tokens"}


async def test_responses_tools_of_codex_go_flat_and_come_back(service):
    tools = [{"type": "function", "strict": False, **LOOK}, {"type": "web_search"},
             {"type": "custom", "name": "patch", "description": "p",
              "format": {"type": "grammar", "syntax": "lark", "definition": "start: X"}},
             {"type": "namespace", "name": "git", "description": "g", "tools": [{"type": "function", **LOOK}]}]
    for name, parts, kind, namespace, field, value in (
            ("look", ('{"q":', ' "x"}'), "function_call", None, "arguments", '{"q": "x"}'),
            ("git__look", ("",), "function_call", "git", "arguments", "{}"),
            ("patch", ('{"input": "a\\n', 'b"}'), "custom_tool_call", None, "input", "a\nb")):
        service.answers["omni.invalid"] = lambda _: call(name, *parts)
        events, _ = frames(await respond(service, tools=tools, tool_choice="auto", stream=True))
        item = events[-1]["response"]["output"][1]
        assert item["type"] == kind and item["name"] == name.split("__")[-1] and item.get("namespace") == namespace
        assert item[field] == value and item["status"] == "completed"
        whole = (await respond(service, tools=tools)).json()["output"][1]
        assert whole["type"] == kind and whole[field] == value
        service.answers["omni.invalid"] = lambda _: sse({"content": "ok"})
        await respond(service, [
            {"type": "message", "role": "developer", "content": [{"type": "input_text", "text": "rules"}]},
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "go"}]},
            {"type": "reasoning", "summary": [], "encrypted_content": None}, item,
            {"type": f"{kind}_output", "call_id": item["call_id"], "output": "done"}],
            tools=tools, instructions="base")
        sent = service.asked[-1][1]
        assert [tool["function"]["name"] for tool in sent["tools"]] == ["look", "patch", "git__look"]
        assert sent["messages"][0]["content"] == "base\n\nrules"
        assert sent["messages"][2]["tool_calls"][0]["function"]["name"] == name
        assert sent["messages"][3] == {"role": "tool", "tool_call_id": "up_1", "content": "done"}


async def test_responses_json_schema_is_passed_on(service):
    schema = {"type": "json_schema", "name": "n", "schema": {"type": "object"}, "strict": True}
    await respond(service, text={"format": schema})
    assert service.asked[-1][1]["response_format"] == {
        "type": "json_schema", "json_schema": {"name": "n", "schema": {"type": "object"}, "strict": True}}


def test_a_long_tool_name_fits_and_keeps_its_origin():
    space = "s" * 60
    tools = [{"type": "namespace", "name": space, "tools": [{"type": "function", "name": name} for name in ("one", "two")]}]
    wire = ResponsesWire({"input": "x", "tools": tools})
    names = [tool["name"] for tool in wire.request["tools"]]
    assert all(len(name) <= 64 for name in names) and names[0] != names[1]
    assert wire._item({"type": "tool_use", "id": "c", "name": names[1]})["name"] == "two"


@pytest.mark.parametrize("path, fields", [
    ("chat/completions", {}), ("chat/completions", {"messages": "x"}), ("chat/completions", {"messages": [{}]}),
    ("chat/completions", {"messages": [], "n": 2}), ("chat/completions", {"messages": [], "functions": [{}]}),
    ("chat/completions", {"messages": [{"role": "user", "content": [{"type": "input_audio"}]}]}),
    ("chat/completions", {"messages": [], "tool_choice": "required"}),
    ("chat/completions", {"messages": [], "stream_options": 1}),
    ("responses", {}), ("responses", {"input": 5}), ("responses", {"input": "x", "previous_response_id": "resp_1"}),
    ("responses", {"input": [{"type": "item_reference", "id": "x"}]}), ("responses", {"input": "x", "tools": [{}]}),
    ("responses", {"input": [{"role": "user", "content": [{"type": "input_image", "file_id": "f"}]}]}),
    ("responses", {"input": "x", "model": "gpt-5"})])
async def test_a_bad_request_gets_an_openai_error(service, path, fields):
    answer = await service.client.post(f"/v1/{path}", headers=service.headers(),
                                       json={"model": "freemodels-light", **fields})
    assert answer.status_code == 400 and answer.json()["error"]["type"] == "invalid_request_error"
    assert "type" not in answer.json() and not service.asked


async def test_failures_use_the_openai_shape(service):
    answer = await service.client.post("/v1/responses", json={})
    assert answer.status_code == 401 and answer.json()["error"]["code"] == "invalid_api_key"

    async def fail(_):
        await asyncio.sleep(0.1)  # past the first ping, so the stream has begun
        return httpx.Response(200, text='data: {"error":{"code":"context_length_exceeded","message":"x"}}\n\n')
    service.answers = {"omni.invalid": fail, "free.invalid": fail}
    assert (await chat(service)).json()["error"]["code"] == "context_length_exceeded"
    streamed = await chat(service, stream=True)
    chunks, done = frames(streamed)
    assert ": ping" in streamed.text and not done and chunks[-1]["error"]["code"] == "context_length_exceeded"
    events, _ = frames(await respond(service, stream=True))
    assert events[-1]["type"] == "response.failed"
    assert events[-1]["response"]["error"]["code"] == "context_length_exceeded"


async def test_session_headers_and_model_list(service):
    for header in ("session-id", "x-session-id"):
        headers = {"authorization": f"Bearer {service.keys[0]}", header: header}
        await service.client.post("/v1/responses", headers=headers, json={"model": "freemodels-light", "input": "x"})
        assert (await service.route(session=header))["route"]["model"] == MODEL["omni.invalid"]
    models = (await service.client.get("/v1/models", headers=service.headers())).json()
    assert models["object"] == "list" and {row["object"] for row in models["data"]} == {"model"}
