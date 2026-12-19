"""Password hashing helpers."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for passwords (32-character hexadecimal digest)."""

    def md5_hash(self, text):
        if text is None:
            raise ValueError("Text to hash cannot be None.")
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
