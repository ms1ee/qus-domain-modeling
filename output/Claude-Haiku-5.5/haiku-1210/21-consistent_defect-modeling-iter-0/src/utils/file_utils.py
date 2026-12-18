"""File helpers: reading employee files and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading/writing helpers."""

    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_lines(self, path: str) -> list:
        """Read a text file and return its lines. Tries UTF-8 first, then GBK."""
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码")

    def write_text(self, path: str, content: str) -> str:
        """Write text content to a file and return its absolute path."""
        absolute_path = os.path.abspath(path)
        with open(absolute_path, "w", encoding="utf-8-sig") as handle:
            handle.write(content)
        return absolute_path

    def build_result_filename(self, now: datetime) -> str:
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        return f"LotteryResults_{now:%Y%m%d_%H%M%S}.txt"
