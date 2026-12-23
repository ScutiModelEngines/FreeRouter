"""The log of slow requests and freezes: what is written, and that it holds places only."""
import asyncio
import time

from freerouter import stalls
from freerouter.stalls import FreezeWatch, SlowRequests, Stalls


def test_a_freeze_names_its_place(monkeypatch):
    monkeypatch.setattr(stalls, "FREEZE", 0.2)
    monkeypatch.setattr(stalls, "TICK", 0.03)

    async def run():
        found = Stalls()
        watch = FreezeWatch(found)
        await watch.start()
        await asyncio.sleep(0.4)
        assert not [item for item in found.items() if item["kind"] == "event loop"]
        time.sleep(0.5)
        await asyncio.sleep(0.2)
        await watch.stop()
        [freeze] = [item for item in found.items() if item["kind"] == "event loop"]
        assert freeze["seconds"] >= 0.4 and "test_stalls.py" in freeze["place"]

    asyncio.run(run())


def test_only_a_slow_start_is_logged_without_its_query(monkeypatch):
    monkeypatch.setattr(stalls, "SLOW", 0.1)
    found = Stalls()

    async def app(scope, receive, send):
        await asyncio.sleep(scope["before"])
        await send({"type": "http.response.start"})
        await asyncio.sleep(scope["after"])

    async def send(message):
        pass

    async def ask(path, before, after=0.0):
        await SlowRequests(app, found)({"type": "http", "method": "GET", "path": path, "query_string": b"key=secret",
                                        "before": before, "after": after}, None, send)

    async def run():
        await ask("/api/a\nb", 0.15)
        await ask("/health", 0, 0.15)  # a long answer that started at once
        await ask("/v1/messages", 0.15)
        try:
            await asyncio.wait_for(ask("/api/left", 5), 0.15)
        except TimeoutError:
            pass

    asyncio.run(run())
    assert [item["place"] for item in found.items()] == ["GET '/api/left'", r"GET '/api/a\nb'"]
