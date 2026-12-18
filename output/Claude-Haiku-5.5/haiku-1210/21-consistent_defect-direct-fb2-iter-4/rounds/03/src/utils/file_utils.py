"""File input/output helpers."""

import os
from datetime import datetime


class FileUtils:
    """Reads employee lists and writes result files."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def read_lines(self, path):
        """Read a text/CSV file, trying several encodings. Raises OSError or ValueError."""
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"Unable to decode file: {last_error}")

    def write_text(self, path, content):
        """Write text content to a file using UTF-8, creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def build_report_filename(self, now=None):
        """Return file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        now = now or datetime.now()
        return f"LotteryResults_{now:%Y%m%d_%H%M%S}.txt"

    def build_report_path(self, directory=None, now=None):
        """Return full path of the report file in the given (or current) directory."""
        return os.path.join(directory or os.getcwd(), self.build_report_filename(now))
