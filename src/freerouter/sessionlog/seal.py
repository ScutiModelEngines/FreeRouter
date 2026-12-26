"""Compresses and encrypts the text of the records. Its key is a secret in settings.db, so secret.key guards both."""
from __future__ import annotations

import base64
import hmac
import json
import os
import threading
import zlib
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..settings_db import SecretKeyError, SettingsDb

_SECRET = "sessions.key"
_SEALED = b"\x01"  # records from before the encryption start with zlib's 0x78
_NONCE = 12


class Seal:
    def __init__(self, settings: SettingsDb) -> None:
        self._settings = settings
        self._lock = threading.Lock()
        self._saved: bytes | None = None

    def _key(self) -> bytes:
        with self._lock:
            if self._saved is None:
                saved = self._settings.get_secret(_SECRET)
                if saved is None:
                    saved = base64.b64encode(AESGCM.generate_key(256)).decode()
                    self._settings.update(secrets={_SECRET: saved})
                self._saved = base64.b64decode(saved)
            return self._saved

    def digest(self, data: bytes) -> bytes:
        """Keyed, so the database does not confirm a guessed text."""
        return hmac.digest(self._key(), data, "sha256")

    def close(self, packed: bytes) -> bytes:
        nonce = os.urandom(_NONCE)
        return _SEALED + nonce + AESGCM(self._key()).encrypt(nonce, packed, None)

    def pack(self, data: bytes) -> bytes:
        return self.close(zlib.compress(data))

    def unpack(self, data: bytes | None) -> Any:
        if data is None:
            return None
        if data[:1] == _SEALED:
            try:
                data = AESGCM(self._key()).decrypt(data[1:1 + _NONCE], data[1 + _NONCE:], None)
            except InvalidTag:
                raise SecretKeyError("The session records were encrypted with another key. "
                                     "Restore the settings.db and secret.key they belong to.") from None
        return json.loads(zlib.decompress(data))

    @staticmethod
    def is_open(data: bytes | None) -> bool:
        return data is not None and data[:1] != _SEALED
