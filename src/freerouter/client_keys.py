"""The client keys for /v1, which can also be edited and rotated."""
from __future__ import annotations

import secrets
import time

from scuti_tool_common.tokens import TokenStore, _hash


class ClientKeys(TokenStore):
    # Uses the store's own lock and file helpers; the dependency is pinned to one commit.
    def edit(self, key_id: str, changes: dict) -> dict | None:
        """`changes` holds name, rate or expires; None removes a limit. The key's row, or None for an unknown key."""
        def apply(row: dict) -> None:
            for name, value in changes.items():
                if value is None:
                    row.pop(name, None)
                else:
                    row[name] = value
        return self._change(key_id, apply)

    def rotate(self, key_id: str) -> dict | None:
        """A new token for the same key. The old one stops at once, and the key's time starts again."""
        token = self._prefix + secrets.token_urlsafe(32)

        def apply(row: dict) -> None:
            now = int(time.time())
            if row.get("expires"):
                row["expires"] = now + row["expires"] - row["created"]
            row.update(created=now, last_used=None, hash=_hash(token))
        row = self._change(key_id, apply)
        return row and {**row, "token": token}

    def _change(self, key_id: str, apply) -> dict | None:
        with self._edit() as rows:
            for row in rows:
                if row["id"] == key_id:
                    apply(row)
                    self._save(rows)
                    return {name: value for name, value in row.items() if name != "hash"}
        return None
