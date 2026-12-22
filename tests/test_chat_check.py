"""The chat check tool against the real app on a local port, with a fake provider behind it."""
import asyncio
import json
import sys
from pathlib import Path

import pytest
import uvicorn
from test_serving import Service, sse, tool_call

sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
import chat_check


@pytest.mark.parametrize("calls_tool", [True, False])
async def test_the_three_steps_and_a_model_that_ignores_the_tool(tmp_path, capsys, calls_tool):
    service = Service(tmp_path)
    await service.qualify()

    def answer(request):
        body = json.loads(request.content)
        fresh = body["messages"][-1]["role"] == "user"
        if calls_tool and body.get("tools") and fresh:
            reply = tool_call()
            return type(reply)(200, headers=reply.headers, text=reply.text.replace('"look"', '"get_weather"'))
        return sse({"content": "hello"})
    service.answers["omni.invalid"] = service.answers["free.invalid"] = answer
    server = uvicorn.Server(uvicorn.Config(service.app, port=29931, log_config=None))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.02)
    router = chat_check.Router("http://127.0.0.1:29931", service.keys[0])
    try:
        if calls_tool:
            await asyncio.to_thread(chat_check.check, router, "light")
        else:
            with pytest.raises(chat_check.Failed, match="without calling the tool"):
                await asyncio.to_thread(chat_check.check, router, "light")
        with pytest.raises(chat_check.Failed, match="401"):
            await asyncio.to_thread(chat_check.Router("http://127.0.0.1:29931", "wrong").json, "/v1/models")
    finally:
        server.should_exit = True
        await task
        await service.client.aclose()
        await service.http.aclose()
    out = capsys.readouterr().out
    print(out)
    assert service.keys[0] not in out and "provider/org/alpha:free" in out
    assert ("3. Answer from the tool result" in out) is calls_tool


def test_the_saved_key_is_found_and_a_missing_one_is_empty(tmp_path):
    file = tmp_path / ".env.client"
    assert chat_check.saved_key(file) == ""
    file.write_text("# note\n\nOTHER=x\nFREEROUTER_CLIENT_KEY = \"fr_mock\"\n", "utf-8-sig")
    assert chat_check.saved_key(file) == "fr_mock"
