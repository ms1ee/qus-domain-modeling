"""Password hashing utilities (MD5, as required by the PRD)."""
import hashlib


class Encryptor:
    def md5_hash(self, text) -> str:
        """Return the 32-character hexadecimal MD5 digest of text."""
        data = "" if text is None else str(text)
        return hashlib.md5(data.encode("utf-8")).hexdigest()


encryptor = Encryptor()
