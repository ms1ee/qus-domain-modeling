"""Password hashing helpers based on MD5 (32-character hexadecimal digest)."""
import hashlib
import hmac


class Encryptor:
    """Provides MD5 hashing for stored passwords."""

    def md5_hash(self, text) -> str:
        """Return the 32-character lowercase MD5 hex digest of the text."""
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()

    def verify(self, plain_text, hashed) -> bool:
        """Check that plain_text hashes to the stored hashed value."""
        return hmac.compare_digest(self.md5_hash(plain_text), str(hashed or ""))


encryptor = Encryptor()
