"""Password hashing helpers."""

import hashlib


class Encryptor:
    """Provides MD5 hashing used to store passwords."""

    def md5_hash(self, text: str) -> str:
        """Return the 32-character hexadecimal MD5 digest of the text."""
        data = "" if text is None else str(text)
        return hashlib.md5(data.encode("utf-8")).hexdigest()


encryptor = Encryptor()
