"""Password hashing helper based on MD5 (32-character hexadecimal digests)."""
import hashlib


class Encryptor:
    def md5_hash(self, text):
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
