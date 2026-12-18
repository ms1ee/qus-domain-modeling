"""Password hashing utilities."""
import hashlib


class Encryptor:
    @staticmethod
    def md5_hash(text):
        """Return the 32-character MD5 hex digest of the given text."""
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
