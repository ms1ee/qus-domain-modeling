"""File access helpers: reading input files and writing timestamped results."""

import datetime
import os


class FileUtils:
    """Provides file reading and timestamped saving utilities."""

    REPORT_DIR = "."

    def __init__(self, report_dir=None):
        self.report_dir = report_dir or self.REPORT_DIR

    def read_lines(self, path):
        """Read all lines of a text/CSV file, trying UTF-8 first and GBK as fallback."""
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                return f.read().splitlines()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as f:
                return f.read().splitlines()

    def build_timestamped_name(self, prefix):
        """Return a file name such as lottery_result_20240101_120000.txt."""
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{prefix}_{ts}.txt"

    def save_text(self, content, prefix):
        """Save text content to a timestamped TXT file and return its absolute path.

        If a file with the same timestamp already exists, a numeric suffix
        (_1, _2, ...) is appended so that earlier results are never overwritten.
        """
        os.makedirs(self.report_dir, exist_ok=True)
        base_name = self.build_timestamped_name(prefix)
        stem, ext = os.path.splitext(base_name)
        path = os.path.join(self.report_dir, base_name)
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.report_dir, f"{stem}_{counter}{ext}")
            counter += 1
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return os.path.abspath(path)
