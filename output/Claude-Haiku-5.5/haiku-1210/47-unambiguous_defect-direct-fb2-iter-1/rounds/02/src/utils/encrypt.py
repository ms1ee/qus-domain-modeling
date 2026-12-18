"""Password hashing utilities."""

import hashlib


class Encryptor:
    """Provides MD5 hashing used for password storage."""

    def md5_hash(self, text):
        """Return the 32-character lowercase hexadecimal MD5 digest of text."""
        if text is None:
            raise ValueError("Cannot hash None")
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()

    def verify(self, text, hashed):
        """Return True if text hashes to the given digest."""
        return self.md5_hash(text) == hashed


encryptor = Encryptor()
