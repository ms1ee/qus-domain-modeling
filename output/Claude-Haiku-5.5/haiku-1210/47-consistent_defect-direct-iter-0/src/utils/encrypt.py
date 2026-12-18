"""Password hashing helpers (MD5, 32-character hexadecimal digest)."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for stored passwords."""

    def md5_hash(self, text):
        """Return the 32-character lowercase MD5 hex digest of the given text."""
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()

    def verify(self, text, digest):
        """Return True if the MD5 hash of text equals digest."""
        return self.md5_hash(text) == str(digest)


encryptor = Encryptor()
