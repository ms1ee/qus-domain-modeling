"""Password hashing utilities (MD5, 32 hexadecimal characters)."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for stored passwords."""

    def md5_hash(self, text):
        """Return the 32-character lowercase hexadecimal MD5 digest of the text."""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
