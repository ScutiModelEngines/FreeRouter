"""Backups: what is in one, how many are kept, a failure that leaves nothing half done, download and restore."""
import sqlite3

import httpx
import pytest
from cryptography.fernet import Fernet
from scuti_tool_common.admin_auth import AdminAuth
from starlette.testclient import TestClient

from freerouter.app import build_app
from freerouter.backup import KEEP, Backups
from freerouter.events import Events
from freerouter.restore import pack
from freerouter.settings_db import SettingsDb


def test_a_backup_restores_the_secrets_and_leaves_the_records_out(tmp_path):
    settings = SettingsDb(tmp_path)
    settings.update(secrets={"source.omniroute.key": "mock-key"})
    for name in ("sessions.db", "sessions.db-wal", "admin_sessions.json", "freemodels_names.json", "half.tmp"):
        (tmp_path / name).write_text("{}", encoding="utf-8")
    backups = Backups(tmp_path, Events(settings))
    for day in range(1, KEEP + 3):
        backups.make(f"2026-01-{day:02}")
    kept = sorted(path.name for path in (tmp_path / "backups").iterdir())
    assert len(kept) == KEEP and kept[0] == "2026-01-03"
    copy = tmp_path / "backups" / kept[-1]
    names = {path.name for path in copy.iterdir()}
    assert {"settings.db", "secret.key", "freemodels_names.json"} <= names
    assert not names & {"sessions.db", "sessions.db-wal", "admin_sessions.json", "half.tmp"}
    assert SettingsDb(copy).get_secret("source.omniroute.key") == "mock-key"


def test_a_failed_backup_leaves_no_folder(tmp_path):
    (tmp_path / "settings.db").write_text("not a database, only some long enough text to be read as one" * 20)
    with pytest.raises(sqlite3.DatabaseError):
        Backups(tmp_path, None).make("2026-01-01")
    assert not list((tmp_path / "backups").iterdir())


UI = {"X-FreeRouter-UI": "1"}
PASSWORD = "correct horse battery"


class Box:
    """The app in one data folder; `restart` builds it again as `__main__` does."""

    def __init__(self, folder):
        self.folder = folder
        self.restarts = 0
        self.app = self.build()
        self.auth_code = AdminAuth(folder)._issue_code()

    def build(self):
        def restart():
            self.restarts += 1
        return build_app(self.folder, transport=httpx.MockTransport(lambda _: httpx.Response(404)), restart=restart)

    def client(self):
        return TestClient(self.app, headers=UI)


@pytest.fixture
def box(tmp_path):
    made = Box(tmp_path)
    client = made.client()
    assert client.post("/api/auth/setup", json={"code": made.auth_code, "password": PASSWORD}).status_code == 204
    made.cookies = client.cookies
    made.http = client
    return made


def restarted(box):
    box.app = box.build()
    box.http = box.client()
    box.http.cookies = box.cookies
    return box.http


def names(client):
    return [row["name"] for row in client.get("/api/clients").json()]


def test_a_restore_waits_for_the_restart_and_can_be_undone(box):
    settings = SettingsDb(box.folder)
    settings.update(secrets={"source.omniroute.key": "old-key", "sessions.key": "first"})
    box.http.post("/api/clients", json={"name": "before"})
    assert box.http.post("/api/backups").status_code == 204
    [row] = box.http.get("/api/backups").json()["backups"]
    assert row["kind"] == "manual" and row["size"] > 0

    settings.update(secrets={"source.omniroute.key": "new-key", "sessions.key": "second"})
    box.http.post("/api/clients", json={"name": "after"})
    (box.folder / "freemodels_names.json").write_text("{}", encoding="utf-8")
    assert box.http.post(f"/api/backups/{row['name']}/restore").status_code == 204
    assert box.restarts == 1
    assert names(box.http) == ["before", "after"]  # nothing changes under the running service

    client = restarted(box)
    assert names(client) == ["before"]
    assert SettingsDb(box.folder).get_secret("source.omniroute.key") == "old-key"
    assert SettingsDb(box.folder).get_secret("sessions.key") == "second"  # the records of now stay readable
    assert not (box.folder / "freemodels_names.json").exists()
    assert not (box.folder / "backups" / "restore-ready").exists()

    [undo] = [item for item in client.get("/api/backups").json()["backups"] if item["kind"] == "restore"]
    assert client.post(f"/api/backups/{undo['name']}/restore").status_code == 204
    assert names(restarted(box)) == ["before", "after"]


def test_a_download_needs_the_password_and_restores_as_a_file(box):
    SettingsDb(box.folder).update(secrets={"source.omniroute.key": "mock-key"})
    box.http.post("/api/backups")
    path = f"/api/backups/{box.http.get('/api/backups').json()['backups'][0]['name']}/download"
    wrong = box.http.post(path, json={"password": "a wrong password"})
    assert wrong.status_code == 403 and b"PK" not in wrong.content
    packed = box.http.post(path, json={"password": PASSWORD}).content
    SettingsDb(box.folder).delete("source.omniroute.key")
    assert box.http.post("/api/backups/restore", content=packed).status_code == 204
    restarted(box)
    assert SettingsDb(box.folder).get_secret("source.omniroute.key") == "mock-key"


def test_an_unusable_file_changes_nothing(box, tmp_path_factory):
    other = tmp_path_factory.mktemp("other")
    SettingsDb(other).update(secrets={"a": "b"})
    database = (other / "settings.db").read_bytes()
    bad = [b"not a zip", pack({"notes.txt": b"x"}), pack({"../settings.db": database}), pack({"settings.db": b"x" * 5000}),
           pack({"settings.db": database}), pack({"settings.db": database, "secret.key": Fernet.generate_key()}),
           pack({"settings.db": database, "secret.key": (other / "secret.key").read_bytes(), "tokens.json": b"{"})]
    for data in bad:
        assert box.http.post("/api/backups/restore", content=data).status_code == 400
    assert box.restarts == 0
    assert not list((box.folder / "backups").glob("*"))
    assert box.http.post("/api/backups/..%2f..%2fx/restore").status_code == 404


def test_several_backups_go_at_once_and_nothing_else(box):
    saved = Backups(box.folder, None)
    for name in ("2026-01-01", "2026-01-02", "2026-01-03_101010-manual"):
        saved.make(name)
    refused = [{"names": []}, {"names": "2026-01-01"}, {"names": [1]}, {"names": ["x"] * 101}, {}]
    assert [box.http.post("/api/backups/delete", json=body).status_code for body in refused] == [400] * 5
    names = ["2026-01-01", "2026-01-03_101010-manual", "2025-01-01", "..", "../backups", "", "restore-ready"]
    assert box.http.post("/api/backups/delete", json={"names": names}).status_code == 204
    assert [path.name for path in saved.folder.iterdir()] == ["2026-01-02"]
    assert (box.folder / "settings.db").exists()


def test_an_unsigned_caller_gets_nothing(box):
    stranger = box.client()
    assert stranger.get("/api/backups").status_code == 401
    for path in ("", "/delete", "/restore", "/2026-01-01/download", "/2026-01-01/restore"):
        assert stranger.post(f"/api/backups{path}", json={"password": PASSWORD}).status_code == 401
