"""Password hashing helpers based on MD5."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for stored passwords."""

    @staticmethod
    def md5_hash(text):
        """Return the 32-character lowercase hexadecimal MD5 digest of text."""
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
