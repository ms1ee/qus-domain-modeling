"""Password hashing utilities (MD5, 32-character hexadecimal digest)."""
import hashlib


class Encryptor:
    """Provides MD5 hashing used for storing passwords."""

    def md5_hash(self, text):
        """Return the 32-character lowercase hexadecimal MD5 digest of the given text."""
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
