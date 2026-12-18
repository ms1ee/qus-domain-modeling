"""Password hashing utilities."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for stored passwords."""

    def md5_hash(self, text) -> str:
        """Return the 32-character lowercase hexadecimal MD5 digest of text."""
        if text is None:
            raise ValueError("Cannot hash an empty value.")
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
