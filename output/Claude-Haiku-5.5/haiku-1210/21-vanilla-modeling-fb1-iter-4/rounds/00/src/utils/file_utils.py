"""File helper functions: reading employee lists and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading/writing helpers used across the application."""

    # utf-8-sig handles UTF-8 with or without BOM; gbk covers common Chinese Windows exports.
    READ_ENCODINGS = ("utf-8-sig", "gbk")
    WRITE_ENCODING = "utf-8"

    def read_lines(self, path):
        """Read a text file and return its lines without line terminators."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise OSError(f"Unable to decode file: {path}") from last_error

    def write_text(self, path, content):
        """Write text content to the given path, creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding=self.WRITE_ENCODING) as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_result_filename(self, when=None):
        """Return the result file name in the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"LotteryResults_{when:%Y%m%d_%H%M%S}.txt"

    def build_result_path(self, directory=None, when=None):
        """Return the full path for a result file inside the given directory."""
        directory = directory or os.getcwd()
        return os.path.join(directory, self.build_result_filename(when))
