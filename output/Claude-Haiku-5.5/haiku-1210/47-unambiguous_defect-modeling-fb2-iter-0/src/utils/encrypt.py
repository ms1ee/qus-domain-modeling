"""Password hashing utilities."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for password storage."""

    @staticmethod
    def md5_hash(text) -> str:
        """Return the 32-character hexadecimal MD5 digest of the text."""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
