"""Password hashing helpers based on MD5."""
import hashlib


class Encryptor:
    @staticmethod
    def md5_hash(text):
        """Return the 32-character hexadecimal MD5 digest of the given text."""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
