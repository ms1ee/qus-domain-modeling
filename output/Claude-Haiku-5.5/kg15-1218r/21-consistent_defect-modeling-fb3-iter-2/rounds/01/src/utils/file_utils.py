"""File reading, writing and naming helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helper utilities for file input and output."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def read_lines(self, path):
        """Read a text file and return its lines. Tries UTF-8 then GBK."""
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("unsupported file encoding (expected UTF-8 or GBK)")

    def write_text(self, path, content):
        """Write text to a file (UTF-8 with BOM for easy viewing). Returns absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute))
        with open(absolute, "w", encoding="utf-8-sig", newline="\n") as handle:
            handle.write(content)
        return absolute

    def ensure_directory(self, directory):
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def build_timestamp_filename(self, moment=None):
        """Return file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        moment = moment or datetime.now()
        return f"LotteryResults_{moment:%Y%m%d_%H%M%S}.txt"
