"""Password hashing helpers based on MD5."""
import hashlib
import re


class Encryptor:
    _MD5_PATTERN = re.compile(r"^[0-9a-fA-F]{32}$")

    def md5_hash(self, text):
        """Return the 32-character hexadecimal MD5 digest of the text."""
        data = "" if text is None else str(text)
        return hashlib.md5(data.encode("utf-8")).hexdigest()

    def is_md5_hash(self, value):
        """Return True when the value already looks like an MD5 hex digest."""
        return isinstance(value, str) and bool(self._MD5_PATTERN.match(value))


encryptor = Encryptor()
