"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Handles file input/output for the lottery system."""

    ENCODINGS = ("utf-8-sig", "gbk")
    RESULT_FILE_PREFIX = "LotteryResults"

    def read_lines(self, path):
        """Read all lines of a text file.

        Tries UTF-8 (with optional BOM) first and falls back to GBK.
        Raises FileNotFoundError if the file does not exist and ValueError
        if the encoding cannot be recognized.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在: {path}")
        with open(path, "rb") as handle:
            raw = handle.read()
        text = None
        for encoding in self.ENCODINGS:
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码")
        return text.splitlines()

    def write_text(self, path, content):
        """Write text content (UTF-8) to path, creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def file_exists(self, path):
        """Return True if path points to an existing file."""
        return os.path.isfile(path)

    def generate_result_filename(self, now=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now if now is not None else datetime.now()
        return f"{self.RESULT_FILE_PREFIX}_{current.strftime('%Y%m%d_%H%M%S')}.txt"
