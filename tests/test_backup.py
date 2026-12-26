"""The daily backup: what is in it, how many are kept, and a failure that leaves nothing half done."""
import sqlite3

import pytest

from freerouter.backup import KEEP, Backups
from freerouter.events import Events
from freerouter.settings_db import SettingsDb


def test_a_backup_restores_the_secrets_and_leaves_the_records_out(tmp_path):
    settings = SettingsDb(tmp_path)
    settings.update(secrets={"source.openllm.key": "mock-key"})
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
    assert SettingsDb(copy).get_secret("source.openllm.key") == "mock-key"


def test_a_failed_backup_leaves_no_folder(tmp_path):
    (tmp_path / "settings.db").write_text("not a database, only some long enough text to be read as one" * 20)
    with pytest.raises(sqlite3.DatabaseError):
        Backups(tmp_path, None).make("2026-01-01")
    assert not list((tmp_path / "backups").iterdir())
