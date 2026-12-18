"""Password hashing helpers (MD5, 32 hexadecimal characters)."""
from __future__ import annotations

import hashlib


class Encryptor:
    """Provides MD5 hashing for stored passwords."""

    def md5_hash(self, text: str) -> str:
        if text is None:
            raise ValueError("text must not be None")
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
