"""Password hashing with MD5 (32-character hexadecimal digest)."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for stored passwords."""

    @staticmethod
    def md5_hash(text):
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
