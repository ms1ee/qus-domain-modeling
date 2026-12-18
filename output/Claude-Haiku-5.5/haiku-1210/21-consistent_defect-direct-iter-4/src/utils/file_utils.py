"""File helper utilities for reading employee lists and writing result files."""

import os
from datetime import datetime
from typing import Optional


class FileUtils:
    """Helpers for reading employee lists and writing lottery result files."""

    RESULT_FILE_TEMPLATE = "LotteryResults_{stamp}.txt"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_lines(self, path: str) -> list[str]:
        """Read all lines of a text/CSV file, trying UTF-8 first and GBK second."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码")

    def generate_result_filename(self, when: Optional[datetime] = None) -> str:
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return self.RESULT_FILE_TEMPLATE.format(stamp=when.strftime("%Y%m%d_%H%M%S"))

    def write_text(self, path: str, content: str) -> str:
        """Write text content to a file using UTF-8 and return its absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def file_exists(self, path: str) -> bool:
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)
