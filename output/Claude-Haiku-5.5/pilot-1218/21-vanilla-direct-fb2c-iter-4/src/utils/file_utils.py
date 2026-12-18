"""File handling helpers: reading employee files and writing reports."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and report naming utilities."""

    READ_ENCODINGS = ("utf-8-sig", "gbk")
    WRITE_ENCODING = "utf-8-sig"
    REPORT_PREFIX = "LotteryResults"

    def read_text_lines(self, path):
        """Read a text file and return its lines (without line terminators)."""
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text(self, path, content):
        """Write text content to the given path, creating directories if needed. Returns the path."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(directory)
        with open(path, "w", encoding=self.WRITE_ENCODING, newline="\n") as handle:
            handle.write(content)
        return path

    def ensure_directory(self, directory):
        """Create a directory if it does not exist."""
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def build_report_filename(self, now=None):
        """Return a file name in the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now if now is not None else datetime.now()
        return f"{self.REPORT_PREFIX}_{current:%Y%m%d_%H%M%S}.txt"

    def file_exists(self, path):
        """Return True if the given path is an existing file."""
        return bool(path) and os.path.isfile(path)
