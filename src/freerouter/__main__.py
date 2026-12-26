"""`python -m freerouter`: serve on port 29659 with the data in DATA_DIR (default .data)."""
from __future__ import annotations

import contextlib
import os
import sys
from pathlib import Path

import uvicorn

from .app import build_app

PORT = 29659  # the compose file maps SERVICE_PORT to it
UID = GID = 1000  # who the service runs as in the image


def _drop_root(data_dir: Path) -> None:
    """The image starts as root only to hand the mounted data folder to UID; Docker creates it owned by root."""
    if not hasattr(os, "getuid") or os.getuid() != 0:
        return
    data_dir.mkdir(parents=True, exist_ok=True)
    for path in (data_dir, *data_dir.rglob("*")):
        with contextlib.suppress(OSError):  # some mounts refuse chown; a write then fails with its own error
            os.lchown(path, UID, GID)
    os.setgroups([])
    os.setgid(GID)
    os.setuid(UID)


def _serve(data_dir: Path) -> bool:
    """Until the server ends. True when it must start again, to apply a restored backup."""
    again = False

    def restart() -> None:
        nonlocal again
        again = server.should_exit = True

    # No access log: a query string can hold anything. No proxy headers: nothing trusted sits in front.
    # The graceful timeout ends open /admin event streams well inside compose's 20 s stop grace period.
    server = uvicorn.Server(uvicorn.Config(build_app(data_dir, restart=restart), host="0.0.0.0", port=PORT,
                                           access_log=False, proxy_headers=False, timeout_graceful_shutdown=10))
    try:
        server.run()
    except KeyboardInterrupt:
        return False
    if not server.started:
        sys.exit(3)
    return again


def main() -> None:
    data_dir = Path(os.environ.get("DATA_DIR") or ".data")
    _drop_root(data_dir)
    while _serve(data_dir):
        pass


if __name__ == "__main__":
    main()
