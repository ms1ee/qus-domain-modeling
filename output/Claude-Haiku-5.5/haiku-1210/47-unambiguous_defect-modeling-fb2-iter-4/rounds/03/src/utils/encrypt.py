"""Password hashing helpers."""
import hashlib


class Encryptor:
    @staticmethod
    def md5_hash(text):
        """Return the 32-character lowercase hexadecimal MD5 digest of text."""
        return hashlib.md5(str("" if text is None else text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
