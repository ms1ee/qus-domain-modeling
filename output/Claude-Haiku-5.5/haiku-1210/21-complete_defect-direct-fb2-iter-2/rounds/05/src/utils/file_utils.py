"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Provides text file I/O utilities."""

    def __init__(self):
        self.base_dir = os.getcwd()

    def read_text(self, path):
        """Read a text file and return its lines (UTF-8 preferred, GBK fallback)."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.readlines()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as handle:
                return handle.readlines()

    def write_text(self, path, content):
        """Write text content to a file, creating parent directories. Returns absolute path."""
        abs_path = os.path.abspath(path)
        parent = os.path.dirname(abs_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(abs_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return abs_path

    def default_report_path(self):
        """Return a timestamped TXT file path in the current working directory.

        Filename format: lottery_result_YYYYMMDD_HHMMSS.txt
        If that file already exists, a numeric suffix is appended: lottery_result_YYYYMMDD_HHMMSS_1.txt
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.getcwd()
        path = os.path.join(base, f"lottery_result_{timestamp}.txt")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(base, f"lottery_result_{timestamp}_{counter}.txt")
            counter += 1
        return path

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)
