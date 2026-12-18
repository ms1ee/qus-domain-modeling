"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for reading employee files and writing TXT outputs."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self):
        self.output_dir = os.path.join(os.getcwd(), "output")

    def read_lines(self, path: str) -> list[str]:
        """Read a text file, trying UTF-8 first and GBK as fallback."""
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as fh:
                    return fh.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text(self, path: str, content: str) -> str:
        """Write text to a file (UTF-8), creating parent directories. Returns absolute path."""
        abs_path = os.path.abspath(path)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return abs_path

    def build_output_path(self, prefix: str) -> str:
        """Create a timestamped TXT path inside the output directory."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.txt")

    @staticmethod
    def file_exists(path: str) -> bool:
        return os.path.isfile(path)
