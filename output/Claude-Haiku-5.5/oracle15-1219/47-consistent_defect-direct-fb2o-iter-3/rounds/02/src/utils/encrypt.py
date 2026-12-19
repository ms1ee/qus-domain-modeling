"""Password hashing helpers. Passwords are stored as 32-character MD5 hex digests, as required by the PRD."""
import hashlib


class Encryptor:
    def md5_hash(self, text) -> str:
        data = "" if text is None else str(text)
        return hashlib.md5(data.encode("utf-8")).hexdigest()


encryptor = Encryptor()
