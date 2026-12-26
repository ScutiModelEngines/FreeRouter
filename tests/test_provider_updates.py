"""The updater that runs on the server, with a fake Docker, and what FreeRouter shows of it."""
import json
import shutil

import provider_updates as tool
import pytest

from freerouter.provider_updates import ProviderUpdates

OMNI = tool.PROVIDERS["omniroute"]
NAME = "diegosouzapw/omniroute:latest"


class Mailbox:
    def publish(self, status):
        self.status = json.loads(json.dumps(status))


class Docker:
    """One image name, and a container that holds the image it was last started with."""

    def __init__(self, data):
        self.data = data
        self.tag = self.running = "old"
        self.offered = "new"
        self.calls = []

    def __call__(self, *words, wait=0):
        self.calls.append(words)
        match words:
            case ("inspect", _, form, _):
                return f"{self.running} {NAME}" if "Image" in form else "v1.0.0"
            case ("exec", *_):
                return {"old": "1.0.0", "new": "1.10.0"}[self.running]
            case ("pull", *_):
                self.tag = self.offered
            case ("image", "inspect", *_):
                return self.tag
            case ("tag", image, name) if name == NAME:
                self.tag = image
            case ("compose", "up", *_):
                self.running = self.tag
                if self.running == "new":
                    (self.data / "db").write_text("migrated")
        return ""


@pytest.fixture
def server(tmp_path, monkeypatch):
    data = tmp_path / "providers" / "omniroute" / "data"
    data.mkdir(parents=True)
    (data / "db").write_text("first")
    monkeypatch.setattr(tool, "folder_size", lambda path: 1)
    monkeypatch.setattr(tool, "SPARE_ROOM", 0)
    monkeypatch.setattr(tool, "copy_folder", shutil.copytree)
    return tmp_path, Docker(data), data


def updater(root, docker, healthy=lambda: True):
    status = tool.Status(root, Mailbox())
    made = tool.Updater(root, docker, status, latest=lambda provider: "1.10.0", answers=lambda provider: healthy(),
                        sleep=lambda seconds: None)
    made.check()
    return made, status


def test_versions_compare_by_number():
    assert tool.newer("1.10.0", "1.9.9") and not tool.newer("1.9.9", "1.10.0")
    assert not tool.newer("1.0.0", "1.0.0") and not tool.newer("", "1.0.0") and not tool.newer("1.0.0", "")


def test_an_update_keeps_the_data_and_one_earlier_image(server):
    root, docker, data = server
    made, status = updater(root, docker)
    assert "omniroute" in made.wanted(["omniroute"]) and made.wanted([]) == []
    made.install("omniroute")
    assert docker.running == "new" and (data / "db").read_text() == "migrated"
    assert ("compose", "restart", "omniroute_proxy") in docker.calls
    assert ("tag", "old", "freerouter-before/omniroute:latest") in docker.calls
    assert status.of("omniroute")["current"] == "1.10.0" and made.wanted(["omniroute"]) == []
    saved = data.parent / "data.before-update"
    assert (saved / "data" / "db").read_text() == "first" and not (saved / "unfinished").exists()


def test_a_version_that_does_not_start_is_undone_with_its_data_and_not_tried_again(server):
    root, docker, data = server
    made, status = updater(root, docker, healthy=lambda: docker.running == "old")
    made.install("omniroute")
    assert docker.running == docker.tag == "old" and (data / "db").read_text() == "first"
    assert status.of("omniroute")["note"] == "Did not start, so it was undone."
    assert made.wanted(["omniroute"]) == []
    assert ("image", "rm", "new") in docker.calls


def test_a_restart_of_the_server_in_the_middle_is_undone_by_the_next_run(server):
    root, docker, data = server

    made, _ = updater(root, docker)
    made._undo = lambda *_: None  # the power went off: nothing more runs
    made._healthy = lambda provider: (_ for _ in ()).throw(SystemExit)
    with pytest.raises(SystemExit):
        made.install("omniroute")
    assert (data / "db").read_text() == "migrated"
    again, status = updater(root, docker)
    again.recover()
    assert docker.running == "old" and (data / "db").read_text() == "first"
    assert not (data.parent / "data.before-update").exists() and again.wanted(["omniroute"]) == []


def test_a_release_without_an_image_touches_nothing(server):
    root, docker, _ = server
    docker.offered = "old"
    made, status = updater(root, docker)
    made.install("omniroute")
    assert not any(words[:2] == ("compose", "stop") for words in docker.calls)
    assert "no image" in status.of("omniroute")["note"]
    assert made.wanted(["omniroute"]) == ["omniroute"]


async def test_the_page_asks_and_shows(site, tmp_path):
    assert (await site.client.get("/api/updates")).status_code == 401
    await site.sign_in()
    assert (await site.client.get("/api/updates")).json()["ready"] is False
    assert (await site.client.post("/api/updates/omniroute/install")).status_code == 409
    folder = tmp_path / "updates"
    (folder / "status.json").write_text(json.dumps({"checked": 5, "providers": {
        "omniroute": {"current": "3.8.54", "latest": "3.8.56", "state": "idle", "refused": "3.8.56", "note": "x"}},
        "history": [{"at": 4, "provider": "omniroute", "ok": False, "from": "3.8.54", "to": "3.8.56"}]}))
    row = (await site.client.post("/api/updates/omniroute/install")).json()["providers"][1]
    assert row == {"id": "omniroute", "current": "3.8.54", "latest": "3.8.56", "newer": True, "state": "waiting",
                   "failed": True, "note": "x", "auto": True}
    await site.client.post("/api/updates/check")  # keeps the update that waits
    assert json.loads((folder / "request.json").read_text()) == {"install": ["omniroute"]}
    assert (await site.client.post("/api/updates/other/install")).status_code == 404
    off = await site.client.put("/api/updates/omniroute", json={"auto": False})
    assert off.json()["providers"][1]["auto"] is False
    assert json.loads((folder / "auto.json").read_text()) == {"off": ["omniroute"]}
    assert ProviderUpdates(tmp_path).news() == [
        {"kind": "update_failed", "at": 4, "provider": "omniroute", "from": "3.8.54", "to": "3.8.56"}]
