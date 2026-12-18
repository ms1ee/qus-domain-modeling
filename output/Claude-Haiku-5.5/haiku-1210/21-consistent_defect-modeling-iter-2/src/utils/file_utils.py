"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for reading and writing text files and building result file names."""

    READ_ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_text(self, path):
        """Read a text file, trying several common encodings.

        Raises FileNotFoundError if the file does not exist.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error

    def write_text(self, path, content):
        """Write text content (UTF-8) to the given path and return its absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_result_file_name(self, when=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return "LotteryResults_" + when.strftime("%Y%m%d_%H%M%S") + ".txt"

    def file_exists(self, path):
        """Return True if a regular file exists at the given path."""
        return os.path.isfile(path)
