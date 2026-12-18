"""Password hashing utilities (MD5, as required by the PRD)."""

import hashlib


class Encryptor:
    def md5_hash(self, text: str) -> str:
        """Return the 32-character lowercase hexadecimal MD5 digest of the text."""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
