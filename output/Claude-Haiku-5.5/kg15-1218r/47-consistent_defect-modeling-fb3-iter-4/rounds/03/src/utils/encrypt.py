"""Password hashing helpers (MD5, as required by the PRD)."""
import hashlib


class Encryptor:
    """Produces 32-character MD5 hex digests."""

    def md5_hash(self, text) -> str:
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
