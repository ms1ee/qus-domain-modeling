"""Password hashing with MD5 (32-character hexadecimal digest)."""
import hashlib


class Encryptor:
    def md5_hash(self, text) -> str:
        """Return the 32-character lowercase MD5 hex digest of the text."""
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
