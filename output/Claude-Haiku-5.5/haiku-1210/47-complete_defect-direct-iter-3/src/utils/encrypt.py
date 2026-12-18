"""Password hashing helper using MD5 (32-character hexadecimal digest)."""
import hashlib


class Encryptor:
    """Produces MD5 digests for password storage."""

    def md5_hash(self, text):
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
