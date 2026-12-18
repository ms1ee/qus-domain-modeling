"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Handles text file I/O for employee lists and reports."""

    DEFAULT_OUTPUT_DIR = "output"
    ENCODINGS = ("utf-8-sig", "gbk")
    RESULTS_PREFIX = "LotteryResults"

    def read_text_file(self, path):
        """Read a text file, trying UTF-8 (with BOM) first and GBK as fallback."""
        with open(path, "rb") as handle:
            raw = handle.read()
        for encoding in self.ENCODINGS:
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码。")

    def write_text_file(self, path, content):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_results_filename(self, when=None):
        """Return the file name LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{self.RESULTS_PREFIX}_{when.strftime('%Y%m%d_%H%M%S')}.txt"

    def save_results_file(self, content, directory=None):
        """Save draw results / fairness report to a timestamped TXT file; return absolute path."""
        directory = directory or self.DEFAULT_OUTPUT_DIR
        path = os.path.join(directory, self.build_results_filename())
        return self.write_text_file(path, content)

    def save_timestamped(self, prefix, content, directory=None):
        """Kept for compatibility: saves using the LotteryResults naming format."""
        return self.save_results_file(content, directory)
