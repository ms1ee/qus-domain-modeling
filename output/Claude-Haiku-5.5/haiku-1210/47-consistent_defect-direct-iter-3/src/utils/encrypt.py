"""MD5 hashing helper used for password storage."""
import hashlib


class Encryptor:
    """Provides MD5 hashing of passwords."""

    @staticmethod
    def md5_hash(text):
        """Return the 32-character lowercase hexadecimal MD5 digest of the text."""
        if text is None:
            raise ValueError("text to hash cannot be None")
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
