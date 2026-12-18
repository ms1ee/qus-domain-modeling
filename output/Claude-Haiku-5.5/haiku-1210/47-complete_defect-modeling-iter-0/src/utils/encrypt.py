"""Password hashing utilities (MD5, 32 hexadecimal characters)."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for stored passwords."""

    @staticmethod
    def md5_hash(text):
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
