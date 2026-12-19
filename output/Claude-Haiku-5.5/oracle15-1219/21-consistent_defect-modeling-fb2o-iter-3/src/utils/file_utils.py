"""File helper utilities used for reading employee lists and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and result file naming helpers."""

    RESULT_PREFIX = "LotteryResults"
    READ_ENCODINGS = ("utf-8-sig", "gbk")
    WRITE_ENCODING = "utf-8"

    def __init__(self, base_dir=None):
        self.base_dir = base_dir if base_dir else os.getcwd()

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with BOM support) and then GBK."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error

    def write_text(self, path, content):
        """Write text content to a file, creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(directory)
        with open(path, "w", encoding=self.WRITE_ENCODING) as handle:
            handle.write(content)
        return path

    def ensure_directory(self, directory):
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def file_exists(self, path):
        return os.path.isfile(path)

    def build_result_file_name(self, when=None):
        """Return a name in the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when if when is not None else datetime.now()
        return f"{self.RESULT_PREFIX}_{when:%Y%m%d_%H%M%S}.txt"

    def build_result_path(self, when=None):
        """Return the full path of a new result file in the base directory."""
        return os.path.join(self.base_dir, self.build_result_file_name(when))
