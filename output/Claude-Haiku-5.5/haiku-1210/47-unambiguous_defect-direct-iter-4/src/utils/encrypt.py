"""Password hashing helpers (MD5, as required by the PRD)."""
import hashlib
import re


class Encryptor:
    """Provides MD5 hashing for stored passwords."""

    _MD5_RE = re.compile(r"[0-9a-fA-F]{32}")

    def md5_hash(self, text) -> str:
        """Return the 32-character lowercase hexadecimal MD5 digest of text."""
        if text is None:
            text = ""
        return hashlib.md5(str(text).encode("utf-8")).hexdigest()

    def is_md5_hash(self, value) -> bool:
        """Return True if value already looks like a 32-character MD5 hex digest."""
        return isinstance(value, str) and self._MD5_RE.fullmatch(value) is not None


encryptor = Encryptor()
