"""File reading/writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """File system helpers used by the lottery system."""

    # Result files are saved in the current working directory.
    RESULTS_DIR = ""
    ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_lines(self, path):
        """Read a text file, trying UTF-8 (with BOM) first, then GBK."""
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as error:
                last_error = error
        raise last_error

    def write_text(self, path, content):
        """Write text (UTF-8) to path, creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def build_result_filename(self, when=None):
        when = when or datetime.now()
        return f"LotteryResults_{when:%Y%m%d_%H%M%S}.txt"

    def build_result_path(self, when=None):
        return os.path.join(self.RESULTS_DIR, self.build_result_filename(when))

    def file_exists(self, path):
        return os.path.isfile(path)
