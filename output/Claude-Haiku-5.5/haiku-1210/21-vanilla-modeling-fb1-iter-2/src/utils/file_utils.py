"""File input/output helpers used by the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Reads and writes text files and builds result file names."""

    READ_ENCODINGS = ("utf-8-sig", "gbk")
    WRITE_ENCODING = "utf-8"

    def read_text(self, path):
        """Read a text file, trying several common encodings.

        Raises:
            OSError: if the file cannot be opened.
            ValueError: if the file cannot be decoded with any known encoding.
        """
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"无法识别文件编码: {path}") from last_error

    def write_text(self, path, content):
        """Write text to a file (creating parent directories) and return its absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding=self.WRITE_ENCODING) as handle:
            handle.write(content)
        return os.path.abspath(path)

    def file_exists(self, path):
        """Return True if the given path is an existing regular file."""
        return os.path.isfile(path)

    def build_result_file_name(self, moment=None):
        """Return a file name in the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        moment = moment or datetime.now()
        return f"LotteryResults_{moment.strftime('%Y%m%d_%H%M%S')}.txt"

    def build_result_path(self, directory=None, moment=None):
        """Return the full path for a new result file in the given directory (default: cwd)."""
        directory = directory or os.getcwd()
        return os.path.join(directory, self.build_result_file_name(moment))
