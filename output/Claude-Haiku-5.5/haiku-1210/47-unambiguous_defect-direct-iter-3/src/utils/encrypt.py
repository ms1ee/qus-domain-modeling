"""Password hashing utilities (MD5, 32 hex characters)."""
import hashlib


class Encryptor:
    def md5_hash(self, text):
        """Return the 32-character lowercase MD5 hex digest of text."""
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
