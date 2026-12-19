"""File helper utilities."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and result file naming helpers."""

    RESULT_PREFIX = "LotteryResults_"
    RESULT_EXTENSION = ".txt"

    def exists(self, path):
        """Return True if the given path is an existing regular file."""
        return os.path.isfile(path)

    def read_text(self, path):
        """Read a whole text file using UTF-8 (BOM tolerant)."""
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read()

    def read_lines(self, path):
        """Read a text file and return its lines without line terminators."""
        return self.read_text(path).splitlines()

    def write_text(self, path, content):
        """Write text content to the given path, creating parent folders if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def build_result_filename(self, timestamp=None):
        """Build the result file name: LotteryResults_YYYYMMDD_HHMMSS.txt."""
        if timestamp is None:
            timestamp = datetime.now()
        stamp = timestamp.strftime("%Y%m%d_%H%M%S")
        return f"{self.RESULT_PREFIX}{stamp}{self.RESULT_EXTENSION}"
