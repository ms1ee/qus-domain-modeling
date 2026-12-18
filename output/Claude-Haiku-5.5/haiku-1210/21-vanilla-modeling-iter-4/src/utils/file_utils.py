"""File system helpers for reading inputs and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Helper for reading employee lists and writing TXT result files."""

    RESULT_FILE_PREFIX = "LotteryResults"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def exists(self, path):
        """Return True if the given path points to an existing file."""
        return os.path.isfile(path)

    def read_lines(self, path):
        """Read a text file trying several encodings; returns a list of lines."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error

    def write_text(self, path, content):
        """Write text to a UTF-8 file, creating parent directories if needed.

        Returns the absolute path of the written file.
        """
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_result_file_name(self, when=None):
        """Return file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{self.RESULT_FILE_PREFIX}_{when:%Y%m%d_%H%M%S}.txt"

    def build_result_path(self, directory=None, when=None):
        """Return the full path of a new result file in the given directory."""
        directory = directory or os.getcwd()
        return os.path.join(directory, self.build_result_file_name(when))
