"""Password hashing helpers based on MD5."""
import hashlib


class Encryptor:
    """Produces 32-character hexadecimal MD5 digests."""

    def md5_hash(self, text):
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
