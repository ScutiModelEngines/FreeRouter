"""A daily copy of the settings, keys and model choices in `backups/` of the data folder. Session records stay out."""
from __future__ import annotations

import asyncio
import logging
import re
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

from .events import Events

FOLDER = "backups"
KEEP = 7
CHECK = 3600.0  # seconds
MAX_FILE = 50_000_000
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_LEFT_OUT = ("admin_sessions.json",)

log = logging.getLogger("uvicorn.error")


class Backups:
    def __init__(self, data_dir: Path, events: Events) -> None:
        self._data = Path(data_dir)
        self._folder = self._data / FOLDER
        self._events = events
        self._told = ""  # the day a failure was last told
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def make(self, day: str) -> None:
        """Blocking. Whole or not at all: the copy gets its name when it is complete."""
        if (self._folder / day).exists():
            return
        self._folder.mkdir(mode=0o700, exist_ok=True)
        part = Path(tempfile.mkdtemp(dir=self._folder, prefix="part-"))  # mode 0700
        try:
            with (closing(sqlite3.connect(self._data / "settings.db", timeout=10)) as source,
                  closing(sqlite3.connect(part / "settings.db")) as copy):
                source.backup(copy)
            for path in self._data.iterdir():
                if (path.is_file() and not path.is_symlink() and path.name not in _LEFT_OUT and ".db" not in path.name
                        and path.suffix != ".tmp" and path.stat().st_size <= MAX_FILE):
                    shutil.copy2(path, part / path.name)
            part.rename(self._folder / day)
        finally:
            shutil.rmtree(part, ignore_errors=True)
        days = sorted(path for path in self._folder.iterdir() if path.is_dir() and _DAY.fullmatch(path.name))
        for old in days[:-KEEP]:
            shutil.rmtree(old)

    async def _loop(self) -> None:
        while True:
            day = time.strftime("%Y-%m-%d", time.gmtime())
            try:
                await asyncio.to_thread(self.make, day)
            except Exception as error:
                log.error("The daily backup failed: %s", type(error).__name__)
                if self._told != day:
                    self._told = day
                    await asyncio.gather(asyncio.to_thread(self._events.add, "backup_failed"), return_exceptions=True)
            await asyncio.sleep(CHECK)
