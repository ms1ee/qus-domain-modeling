"""File helper utilities: reading employee files and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading and writing helpers."""

    DEFAULT_DIRECTORY = "lottery_results"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_lines(self, path):
        """Read a text file and return its lines.

        Tries UTF-8 (with optional BOM) first and falls back to GBK.
        Raises FileNotFoundError if the file does not exist and ValueError
        if the file cannot be decoded.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError(f"Unable to decode file (unsupported encoding): {path}")

    def write_text(self, path, content):
        """Write text content to the given path (UTF-8). Returns absolute path."""
        abs_path = os.path.abspath(path)
        directory = os.path.dirname(abs_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(abs_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return abs_path

    @staticmethod
    def build_result_filename(now=None):
        """Return file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now or datetime.now()
        return f"LotteryResults_{current.strftime('%Y%m%d_%H%M%S')}.txt"

    def save_result_file(self, content, directory=None, now=None):
        """Save result content into a timestamped TXT file and return its path."""
        target_dir = directory or os.path.join(os.getcwd(), self.DEFAULT_DIRECTORY)
        path = os.path.join(target_dir, self.build_result_filename(now))
        return self.write_text(path, content)
