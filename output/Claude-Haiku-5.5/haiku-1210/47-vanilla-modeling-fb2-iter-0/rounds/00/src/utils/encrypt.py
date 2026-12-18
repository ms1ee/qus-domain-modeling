"""Password hashing utilities (MD5, as required by the PRD)."""
import hashlib


class Encryptor:
    """Produces 32-character lowercase hexadecimal MD5 digests."""

    def md5_hash(self, text):
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()

    def verify(self, text, hashed):
        return self.md5_hash(text) == str(hashed or "").lower()


encryptor = Encryptor()
