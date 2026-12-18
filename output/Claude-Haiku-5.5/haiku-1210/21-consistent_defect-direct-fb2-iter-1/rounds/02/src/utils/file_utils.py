"""File handling helpers: reading employee files and writing result reports."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading and writing utilities."""

    # utf-8-sig handles UTF-8 with or without BOM; gbk covers common Chinese Windows exports.
    READ_ENCODINGS = ("utf-8-sig", "gbk")
    REPORT_PREFIX = "LotteryResults_"

    def read_lines(self, path):
        """Read all lines from a text/CSV file, trying several encodings.

        Raises FileNotFoundError if the file does not exist and OSError if the
        encoding cannot be recognised.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise OSError(f"无法识别文件编码：{last_error}")

    def build_timestamp_filename(self, now=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now if now is not None else datetime.now()
        return f"{self.REPORT_PREFIX}{current:%Y%m%d_%H%M%S}.txt"

    def write_text(self, filename, content, directory=None):
        """Write text content (UTF-8) to a file and return its absolute path."""
        base_dir = directory if directory else os.getcwd()
        os.makedirs(base_dir, exist_ok=True)
        path = os.path.abspath(os.path.join(base_dir, filename))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path
