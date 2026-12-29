"""`auto`: the Light tier picks Light, Standard or Heavy for each prompt, as ClaudeBridge's Auto."""
import httpx

from seed import give_tier
from serving_site import TOOL, sse

from freerouter.choices import AUTO, catalog_name_choice, choice_of_public


async def test_old_freemodels_ids_still_answer(service):
    service.answers["omni.invalid"] = lambda request: sse({"content": "ok"})
    body = {"model": "freemodels-light", "max_tokens": 5, "messages": [{"role": "user", "content": "hi"}]}
    answer = (await service.client.post("/v1/messages", json=body, headers=service.headers())).json()
    assert answer["model"] == "freemodels-light" and answer["content"][0]["text"] == "ok"


def test_auto_is_a_public_selection_not_a_named_model():
    assert choice_of_public("auto") == AUTO
    assert catalog_name_choice("auto") is None


async def test_auto_is_listed_in_the_model_catalog(service):
    rows = (await service.client.get("/v1/models", headers={"authorization": f"Bearer {service.keys[0]}"})).json()["data"]
    auto = next(row for row in rows if row["id"] == "auto")
    assert auto["display_name"] == "Auto" and auto["available"] is True


async def test_auto_routes_the_prompt_to_the_tier_the_light_tier_picks(service):
    await give_tier(service.registry, "freellmapi", "beta", tier="heavy", assumed=True)
    service.answers = {"omni.invalid": lambda request: sse({"content": "opus"}),
                       "free.invalid": lambda request: sse({"content": "HEAVY-ANSWER"})}
    body = {"model": "auto", "max_tokens": 50, "messages": [{"role": "user", "content": "redesign this"}]}
    answer = (await service.client.post("/v1/messages", json=body, headers=service.headers())).json()
    assert answer["model"] == "heavy"
    assert answer["content"][0]["text"] == "HEAVY-ANSWER"
    assert [host for host, _ in service.asked] == ["omni.invalid", "free.invalid"]
    picker = service.asked[0][1]
    assert "haiku, sonnet or opus" in picker["messages"][-1]["content"] and "redesign this" in picker["messages"][-1]["content"]


async def test_auto_runs_standard_when_the_picker_gives_no_tier(service):
    await give_tier(service.registry, "freellmapi", "beta", tier="standard", assumed=True)
    service.answers = {"omni.invalid": lambda request: sse({"content": "no idea"}),
                       "free.invalid": lambda request: sse({"content": "STANDARD-ANSWER"})}
    body = {"model": "auto", "max_tokens": 50, "messages": [{"role": "user", "content": "hi"}]}
    answer = (await service.client.post("/v1/messages", json=body, headers=service.headers())).json()
    assert answer["model"] == "standard"
    assert answer["content"][0]["text"] == "STANDARD-ANSWER"


async def test_tool_turns_keep_the_tier_without_asking_the_picker_again(service):
    await give_tier(service.registry, "freellmapi", "beta", tier="standard", assumed=True)
    service.answers = {"omni.invalid": lambda request: sse({"content": "sonnet"}),
                       "free.invalid": lambda request: sse({"content": "ANSWER"})}
    first = {"model": "auto", "max_tokens": 50,
             "messages": [{"role": "user", "content": "do a task"}]}
    assert (await service.client.post("/v1/messages", json=first, headers=service.headers())).status_code == 200
    tool = {"model": "auto", "max_tokens": 50, "tools": [TOOL], "messages": [
        {"role": "user", "content": "do a task"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "toolu_1", "name": "look", "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "ok"}]}]}
    assert (await service.client.post("/v1/messages", json=tool, headers=service.headers())).status_code == 200
    assert [host for host, _ in service.asked] == ["omni.invalid", "free.invalid", "free.invalid"]
