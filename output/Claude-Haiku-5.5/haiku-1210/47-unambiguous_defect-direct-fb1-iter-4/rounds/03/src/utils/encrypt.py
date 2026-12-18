"""Password hashing helpers (MD5, 32-character hexadecimal digest)."""

import hashlib


class Encryptor:
    """Provides MD5 hashing for stored passwords."""

    def md5_hash(self, text) -> str:
        """Return the 32-character lowercase hexadecimal MD5 digest of ``text``."""
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()

    def verify(self, text, hashed) -> bool:
        """Return True if ``text`` hashes to ``hashed``."""
        return self.md5_hash(text) == hashed


encryptor = Encryptor()
