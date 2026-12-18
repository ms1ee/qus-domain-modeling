"""File reading, writing and naming helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for reading employee files and writing result files."""

    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with BOM) first and GBK second.

        Raises OSError if the file cannot be opened, UnicodeError if decoding fails.
        """
        with open(path, "rb") as handle:
            raw = handle.read()
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError as exc:
                last_error = exc
        raise UnicodeError(f"Unable to decode file: {path}") from last_error

    def write_text(self, path, content):
        """Write text as UTF-8 and return the absolute path of the written file."""
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        return absolute

    @staticmethod
    def generate_filename(prefix="LotteryResults", now=None):
        """Return a file name such as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        now = now or datetime.now()
        return f"{prefix}_{now.strftime('%Y%m%d_%H%M%S')}.txt"

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)
