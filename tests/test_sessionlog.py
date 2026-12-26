"""The record store: masking, storing a repeated message once, labels, export, pruning and the queue."""
import json
import secrets
import sqlite3
import zlib

import pytest

from freerouter.registry import RouteKey
from freerouter.sessionlog import Attempt, SessionLog, SessionStore, TurnRecord
from freerouter.sessionlog.mask import mask
from freerouter.settings_db import SecretKeyError, SettingsDb

KEY = "sk-" + "a1B2" * 8


def turn(session="s1", at=1.0, messages=("hello",), text="answer", model="freemodels-light"):
    request = {"model": model, "system": "be brief", "tools": [{"name": "look"}],
               "messages": [{"role": "user", "content": item} for item in messages]}
    return TurnRecord("client", session, at, model, request, {"content": [{"type": "text", "text": text}]},
                      200, None, [Attempt("omniroute", "m", "p", "answered", 5.0)], "real-model", 1.0, 2.0)


def test_keys_and_passwords_are_masked_and_images_are_not():
    image = {"type": "base64", "data": "password=abcdefgh"}
    masked = mask({"a": f"key {KEY}", "b": "password='ab\"cdef'", "c": "Bearer abcdefgh12345678",
                   "api_key": "plain", "image": image, "code": "token = get_token()"})
    text = json.dumps(masked)
    assert KEY not in text and "abcdefgh12345678" not in text and "cdef" not in masked["b"]
    assert masked["api_key"] == "[masked]" and masked["image"] == image and masked["code"] == "token = get_token()"


def test_a_session_keeps_each_message_once_and_gives_the_new_ones(tmp_path):
    store = SessionStore(tmp_path, SettingsDb(tmp_path))
    store.add(turn())
    store.add(turn(at=2.0, messages=("hello", "again")))
    row, = store.list()["sessions"]
    assert row["turns"] == 2 and row["errors"] == 0 and row["models"] == ["freemodels-light"]
    first, second = store.get(row["id"])["items"]
    assert [message["content"] for message in second["new_messages"]] == ["again"]
    assert first["tools"] == ["look"] and first["system"] == "be brief" and first["reported_model"] == "real-model"
    with sqlite3.connect(tmp_path / "sessions.db") as db:
        assert db.execute("SELECT count(*) FROM blobs").fetchone()[0] == 4  # system, tools, two messages
    assert store.label(first["id"], "wrong_model", "not it")
    exported = [json.loads(line) for line in store.export(labelled_only=True)]
    assert len(exported) == 1 and exported[0]["request"]["messages"][0]["content"] == "hello"
    assert store.list(label="wrong_model")["sessions"] and not store.list(label="good")["sessions"]
    assert not store.list(provider="freeclaudecode")["sessions"]
    assert store.delete(row["id"]) and not store.list()["sessions"]


def test_pruning_takes_unlabelled_sessions_first(tmp_path):
    store = SessionStore(tmp_path, SettingsDb(tmp_path))
    for index, name in enumerate(("kept", "old", "new")):
        store.add(turn(session=name, at=index, messages=(name + secrets.token_hex(40_000),), text=secrets.token_hex(20_000)))
    kept = next(row for row in store.list()["sessions"] if row["session_id"] == "kept")
    store.label(store.get(kept["id"])["items"][0]["id"], "good", None)
    store.prune(store.size_bytes() - 1)
    assert [row["session_id"] for row in store.list()["sessions"]] == ["new", "kept"]
    store.prune(0)
    assert not store.list()["sessions"]


async def test_the_queue_writes_masked_records_before_it_stops(tmp_path):
    store = SessionStore(tmp_path, SettingsDb(tmp_path))
    log = SessionLog(store, SettingsDb(tmp_path))
    await log.start()
    log.record(turn(text=f"use {KEY}"))
    await log.stop()
    row, = store.list()["sessions"]
    assert KEY not in json.dumps(store.get(row["id"])) and log.dropped == 0
    log.record(turn())  # after stop: counted, not queued
    assert log.dropped == 1


def test_the_text_of_a_record_is_not_readable_on_the_disk(tmp_path):
    store = SessionStore(tmp_path, SettingsDb(tmp_path))
    store.add(turn())
    with sqlite3.connect(tmp_path / "sessions.db") as db:
        packed = [value for row in db.execute("SELECT request, response FROM turns") for value in row]
        packed += [value for value, in db.execute("SELECT data FROM blobs")]
    assert len(packed) == 5
    for value in packed:
        with pytest.raises(zlib.error):
            zlib.decompress(value)


def test_older_records_are_encrypted_once_and_stay_readable(tmp_path, monkeypatch):
    settings = SettingsDb(tmp_path)
    store = SessionStore(tmp_path, settings)
    with monkeypatch.context() as patch:
        patch.setattr("freerouter.sessionlog.seal.Seal.close", lambda _, packed: packed)  # as before the encryption
        for at in (1.0, 2.0, 3.0):
            store.add(turn(at=at, messages=(f"question {at}",)))
    monkeypatch.setattr("freerouter.sessionlog.store.SEAL_BATCH", 2)
    session = store.list()["sessions"][0]["id"]
    before = store.get(session)
    batches = 0
    while store.seal_old():
        batches += 1
    assert batches >= 4 and store.get(session) == before
    with sqlite3.connect(tmp_path / "sessions.db") as db:
        assert db.execute("SELECT count(*) FROM turns WHERE substr(request, 1, 1) = x'78'").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM blobs WHERE substr(data, 1, 1) = x'78'").fetchone()[0] == 0
    assert not SessionStore(tmp_path, settings).seal_old()
    settings.update(secrets={"sessions.key": "A" * 43 + "="})
    with pytest.raises(SecretKeyError):
        SessionStore(tmp_path, settings).get(session)


def test_a_label_names_the_route_that_answered(tmp_path):
    store = SessionStore(tmp_path, SettingsDb(tmp_path))
    store.add(turn())
    store.add(turn(at=2.0))
    first, second = store.get(store.list()["sessions"][0]["id"])["items"]
    store.label(first["id"], "good", None)
    store.label(second["id"], "wrong_model", None)
    key = RouteKey("omniroute", "m", "p")
    assert store.route_labels() == [(key, "wrong_model", 2.0), (key, "good", 1.0)]
