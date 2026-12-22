"""Settings database and connection store: secrets stay encrypted, and a bad key file never costs data."""
import sqlite3

import pytest
from cryptography.fernet import Fernet

from freerouter.providers import PROVIDER_IDS
from freerouter.settings_db import SecretKeyError, SettingsDb
from freerouter.sources import SourceStore, normalise_url

KEY = "sk-test-value"


@pytest.fixture
def store(tmp_path):
    return SourceStore(SettingsDb(tmp_path))


def stored_rows(folder):
    db = sqlite3.connect(folder / "settings.db")
    try:
        return db.execute("SELECT name, value, secret FROM settings ORDER BY name").fetchall()
    finally:
        db.close()


def test_key_is_encrypted_on_disk_and_absent_from_view_and_repr(tmp_path, store):
    store.save("omniroute", "http://host:20128/v1/", KEY)

    assert [(s.name, s.url, s.key) for s in SourceStore(SettingsDb(tmp_path)).load()] == [
        ("omniroute", "http://host:20128", KEY)]
    assert KEY not in repr(store.load()) + repr(store.view()) + repr(stored_rows(tmp_path))
    assert [row["id"] for row in store.view()] == list(PROVIDER_IDS)


@pytest.mark.parametrize("damage", ["missing", "junk", "other key"])
def test_bad_key_file_raises_and_keeps_the_stored_secret(tmp_path, store, damage):
    store.save("omniroute", "http://host", KEY)
    key_file = tmp_path / "secret.key"
    good, rows = key_file.read_bytes(), stored_rows(tmp_path)
    if damage == "missing":
        key_file.unlink()
    else:
        key_file.write_bytes(b"junk" if damage == "junk" else Fernet.generate_key())

    with pytest.raises(SecretKeyError) as caught:
        store.load()
    assert KEY not in str(caught.value)
    with pytest.raises(SecretKeyError):
        store.save("omniroute", "http://new-host", "new-key")

    assert stored_rows(tmp_path) == rows  # the URL is not half-saved either
    assert key_file.exists() is (damage != "missing")
    key_file.write_bytes(good)
    assert store.load()[0].key == KEY


def test_key_is_kept_removed_or_refused(store):
    store.save("omniroute", "http://one", KEY)
    store.save("omniroute", "http://two")
    assert (store.load()[0].url, store.load()[0].key) == ("http://two", KEY)

    with pytest.raises(ValueError):
        store.save("omniroute", "http://three", "bad\nkey")
    assert store.load()[0].url == "http://two"

    store.save("omniroute", "http://two", "")
    assert store.load() == []


def test_login_round_trip(tmp_path, store):
    assert store.login() is None
    store.save_login("me@example.com", "test-password")
    assert store.login() == ("me@example.com", "test-password")
    assert "test-password" not in repr(stored_rows(tmp_path))


@pytest.mark.parametrize("value, expected", [
    (" https://host/v1/ ", "https://host"),
    ("http://host:80/base/v1", "http://host:80/base"),
    ("ftp://host", None),
    ("http://user:pass@host", None),
    ("http://host/?key=1", None),
    ("http://[bad", None),
    ("host:80", None),
])
def test_normalise_url(value, expected):
    assert normalise_url(value) == expected
