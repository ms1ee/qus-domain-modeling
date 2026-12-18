"""Password hashing helpers."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for passwords (32 hexadecimal characters)."""

    @staticmethod
    def md5_hash(text):
        """Return the 32-character MD5 hex digest of the given text."""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
