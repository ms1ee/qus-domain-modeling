"""Password hashing helpers."""
import hashlib


class Encryptor:
    """Provides MD5-based hashing for stored passwords."""

    @staticmethod
    def md5_hash(text):
        """Return the 32-character hexadecimal MD5 digest of text."""
        if text is None:
            raise ValueError("Cannot hash an empty value.")
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
