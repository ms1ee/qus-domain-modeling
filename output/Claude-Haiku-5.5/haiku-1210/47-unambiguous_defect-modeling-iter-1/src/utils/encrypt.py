"""Password hashing utilities (MD5, 32-character hexadecimal digest)."""
import hashlib


class Encryptor:
    @staticmethod
    def md5_hash(text) -> str:
        """Return the 32-character MD5 hex digest of the given text."""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
