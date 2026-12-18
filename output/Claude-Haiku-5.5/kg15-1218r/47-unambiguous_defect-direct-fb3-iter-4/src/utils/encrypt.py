"""Password encryption helpers based on MD5."""

import hashlib


class Encryptor:
    """Produces 32-character MD5 hexadecimal digests."""

    def md5_hash(self, text):
        """Return the 32-character lowercase MD5 hex digest of text."""
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()


encryptor = Encryptor()
