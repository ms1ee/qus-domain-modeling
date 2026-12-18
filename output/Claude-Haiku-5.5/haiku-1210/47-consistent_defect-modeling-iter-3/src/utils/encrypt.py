"""Password hashing with MD5 (32-character hexadecimal digest)."""
import hashlib


class Encryptor:
    def md5_hash(self, text) -> str:
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
