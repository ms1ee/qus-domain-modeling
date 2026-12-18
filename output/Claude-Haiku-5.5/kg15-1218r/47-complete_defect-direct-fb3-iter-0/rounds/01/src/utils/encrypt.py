"""Password encryption helpers based on the MD5 hashing algorithm."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for passwords."""

    @staticmethod
    def md5_hash(text):
        """Return the 32-character lowercase hexadecimal MD5 digest of text."""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
