"""Password hashing utilities (MD5)."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for passwords."""

    def md5_hash(self, text) -> str:
        """Return the 32-character hexadecimal MD5 digest of the text."""
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
