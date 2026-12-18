"""Password hashing utilities (MD5, 32-character hexadecimal digest)."""
import hashlib


class Encryptor:
    def md5_hash(self, text: str) -> str:
        """Return the 32-character MD5 hex digest of the given text."""
        if text is None:
            raise ValueError("Cannot hash an empty value.")
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
