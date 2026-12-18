"""File reading, writing and naming helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for reading employee lists and writing result files."""

    ENCODINGS = ("utf-8-sig", "gbk")
    RESULT_PREFIX = "LotteryResults_"

    def read_text_lines(self, path: str) -> list:
        """Read a text file, trying several encodings. Returns the lines."""
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在: {path}")

        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码")

    def write_text(self, path: str, content: str) -> str:
        """Write text content (UTF-8) to path, creating directories as needed."""
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def generate_filename(self, when: datetime = None) -> str:
        """Return a result file name: LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{self.RESULT_PREFIX}{when:%Y%m%d_%H%M%S}.txt"

    def build_output_path(self, directory: str = None, when: datetime = None) -> str:
        """Return the full path for a new result file."""
        directory = directory or os.getcwd()
        return os.path.join(directory, self.generate_filename(when))

    @staticmethod
    def file_exists(path: str) -> bool:
        return os.path.isfile(path)
