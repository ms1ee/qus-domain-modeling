"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Handles reading employee lists and writing TXT result files."""

    RESULT_DIR = "results"
    READ_ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_text_lines(self, path):
        """Read a text/CSV file and return its lines. Tries several common encodings."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text(self, path, content):
        """Write text content (UTF-8) to path, creating directories as needed. Returns absolute path."""
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_result_path(self, prefix):
        """Build a timestamped TXT path inside the results directory."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.RESULT_DIR, f"{prefix}_{timestamp}.txt")

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)
