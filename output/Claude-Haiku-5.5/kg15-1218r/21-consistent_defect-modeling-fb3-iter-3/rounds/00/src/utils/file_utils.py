"""File helper utilities used by the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and naming helpers."""

    RESULT_PREFIX = "LotteryResults"
    RESULT_TIME_FORMAT = "%Y%m%d_%H%M%S"

    def build_result_file_name(self, when=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when if when is not None else datetime.now()
        return f"{self.RESULT_PREFIX}_{when.strftime(self.RESULT_TIME_FORMAT)}.txt"

    def unique_path(self, path):
        """Return a path that does not yet exist by appending a numeric suffix if needed."""
        base, ext = os.path.splitext(path)
        candidate = path
        counter = 1
        while os.path.exists(candidate):
            candidate = f"{base}_{counter}{ext}"
            counter += 1
        return candidate

    def write_text(self, path, content):
        """Write text content (UTF-8) to the given path, creating directories as needed.

        Returns the absolute path of the written file.
        """
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def read_text(self, path):
        """Read a UTF-8 text file (BOM tolerant) and return its content."""
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read()

    def file_exists(self, path):
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)
