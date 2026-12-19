"""File helper utilities: reading, writing and naming result files."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for text file I/O and result file naming."""

    RESULT_PREFIX = "LotteryResults"

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with BOM support) then GBK."""
        with open(path, "rb") as handle:
            raw = handle.read()
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return raw.decode("gbk", errors="replace")

    def write_text(self, path, content):
        """Write text content to a file using UTF-8, creating directories as needed."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def file_exists(self, path):
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)

    def build_result_file_name(self, when=None):
        """Build file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{self.RESULT_PREFIX}_{when:%Y%m%d_%H%M%S}.txt"

    def build_result_path(self, directory=None, when=None):
        """Build full path for a result file inside the given directory (default: cwd)."""
        directory = directory or os.getcwd()
        return os.path.join(directory, self.build_result_file_name(when))
