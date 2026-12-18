"""Password hashing helpers."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for stored passwords (32 hexadecimal characters)."""

    def md5_hash(self, text):
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
