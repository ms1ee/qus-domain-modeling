"""File access helpers: reading input files and writing timestamped reports."""

import datetime
import os


class FileUtils:
    """Provides file reading and timestamped saving utilities."""

    REPORT_DIR = "lottery_reports"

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
        """Return a file name such as lottery_report_20240101_120000.txt."""
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{prefix}_{ts}.txt"

    def save_text(self, content, prefix):
        """Save text content to a timestamped TXT file and return its absolute path."""
        os.makedirs(self.report_dir, exist_ok=True)
        path = os.path.join(self.report_dir, self.build_timestamped_name(prefix))
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return os.path.abspath(path)
