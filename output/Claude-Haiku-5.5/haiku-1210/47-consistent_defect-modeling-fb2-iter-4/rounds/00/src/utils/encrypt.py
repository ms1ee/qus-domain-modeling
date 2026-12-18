"""Password hashing helpers."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for stored passwords."""

    def md5_hash(self, text) -> str:
        """Return the 32-character lowercase hexadecimal MD5 digest of text."""
        return hashlib.md5(str("" if text is None else text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
