"""File helper utilities: reading import files and saving TXT reports."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading and writing helpers."""

    # utf-8-sig handles BOM-prefixed UTF-8; gbk covers files saved by Chinese Windows tools.
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir="."):
        self.output_dir = output_dir

    def read_text_lines(self, path):
        """Read a text file and return its lines. Raises FileNotFoundError or ValueError."""
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件。")

    @staticmethod
    def generate_filename(now=None):
        """Return the report file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now if now is not None else datetime.now()
        return "LotteryResults_" + current.strftime("%Y%m%d_%H%M%S") + ".txt"

    def write_text(self, path, content):
        """Write text content to path (UTF-8), creating directories as needed. Returns absolute path."""
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def save_text(self, content, directory=None):
        """Save content as a timestamped TXT file in the given directory. Returns the file path."""
        target_dir = directory if directory is not None else self.output_dir
        path = os.path.join(target_dir, self.generate_filename())
        return self.write_text(path, content)
