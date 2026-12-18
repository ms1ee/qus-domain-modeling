"""Password hashing utilities (MD5, as required by the PRD)."""
import hashlib


class Encryptor:
    """Provides MD5 hashing of text values."""

    def md5_hash(self, text):
        """Return the 32-character hexadecimal MD5 digest of the text."""
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
