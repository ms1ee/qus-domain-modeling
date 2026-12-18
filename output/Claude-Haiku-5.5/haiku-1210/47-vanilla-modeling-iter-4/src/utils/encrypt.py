"""Password hashing helpers (MD5, as required by the PRD)."""
import hashlib


class Encryptor:
    """Provides MD5 hashing for stored passwords."""

    @staticmethod
    def md5_hash(text) -> str:
        """Return the 32-character lowercase hexadecimal MD5 digest of the text."""
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
