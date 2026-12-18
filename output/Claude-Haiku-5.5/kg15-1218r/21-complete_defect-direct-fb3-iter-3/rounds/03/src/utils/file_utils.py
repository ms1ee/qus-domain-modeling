"""File helper utilities: reading employee lists and writing TXT reports."""

import os
from datetime import datetime


class FileUtils:
    """Simple file operations used by the lottery system."""

    ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.path.join(os.getcwd(), "lottery_output")

    def read_text(self, path):
        """Read a text file, trying several common encodings."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text(self, path, content):
        """Write text content (UTF-8) to the given path and return its absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_output_path(self, prefix):
        """Build a timestamped TXT output path inside the output directory."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{prefix}_{timestamp}.txt")
