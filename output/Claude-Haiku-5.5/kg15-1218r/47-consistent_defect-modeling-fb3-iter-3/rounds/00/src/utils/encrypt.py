"""Password hashing helpers."""

import hashlib


class Encryptor:
    """Provides MD5 hashing for password storage (32 hexadecimal characters)."""

    @staticmethod
    def md5_hash(text):
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
