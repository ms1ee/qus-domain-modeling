"""Password hashing utilities."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for password storage."""

    def md5_hash(self, text):
        """Return the 32-character hexadecimal MD5 digest of the given text."""
        if text is None:
            raise ValueError("Text to hash cannot be None.")
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
