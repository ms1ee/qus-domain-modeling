"""Password encryption helpers using MD5."""
import hashlib


class Encryptor:
    def md5_hash(self, text):
        """Return the 32-character hexadecimal MD5 digest of the text."""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
