"""Password hashing using MD5 (32 hexadecimal characters)."""

import hashlib


class Encryptor:
    """Provides MD5 hashing for stored passwords."""

    @staticmethod
    def md5_hash(text: str) -> str:
        """Return the 32-character MD5 hex digest of the given text."""
        if text is None:
            raise ValueError("Cannot hash an empty value.")
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
