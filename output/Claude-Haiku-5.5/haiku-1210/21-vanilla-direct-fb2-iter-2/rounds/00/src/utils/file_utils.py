"""File reading and writing helpers (standard library only)."""

import os
from datetime import datetime

RESULT_FILE_PREFIX = "LotteryResults_"
RESULT_FILE_SUFFIX = ".txt"


class FileUtils:
    """Helpers for reading employee lists and writing result files."""

    def __init__(self, default_dir=None):
        self.default_dir = default_dir or os.getcwd()

    @staticmethod
    def read_lines(path):
        """Read a text file, trying UTF-8 (with BOM support) first and GBK second.

        Raises FileNotFoundError if the file does not exist and
        UnicodeDecodeError (a ValueError) if the encoding cannot be determined.
        """
        last_error = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as error:
                last_error = error
        raise last_error

    @staticmethod
    def write_text(path, content):
        """Write text content (UTF-8) to path, creating parent directories if needed.

        Returns the absolute path of the written file.
        """
        absolute_path = os.path.abspath(path)
        directory = os.path.dirname(absolute_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute_path

    @staticmethod
    def generate_result_filename(now=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now or datetime.now()
        return f"{RESULT_FILE_PREFIX}{current.strftime('%Y%m%d_%H%M%S')}{RESULT_FILE_SUFFIX}"

    def build_result_path(self, directory=None, now=None):
        """Return the full path for a new result file."""
        return os.path.join(directory or self.default_dir, self.generate_result_filename(now))

    @staticmethod
    def file_exists(path):
        """Return True if path refers to an existing regular file."""
        return os.path.isfile(path)
