"""Password hashing helpers (MD5, 32-character hexadecimal digest)."""
import hashlib


class Encryptor:
    """Hashes text with MD5."""

    @staticmethod
    def md5_hash(text):
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
