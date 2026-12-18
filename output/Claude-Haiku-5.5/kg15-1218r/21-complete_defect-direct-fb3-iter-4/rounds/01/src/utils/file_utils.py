"""File helper functions used by the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Reads and writes text files and builds output paths."""

    DEFAULT_OUTPUT_DIR = "output"

    def file_exists(self, path):
        return os.path.isfile(path)

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with BOM) first and GBK second."""
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码。")

    def write_text(self, path, content):
        """Write text to a file (UTF-8), creating parent directories if needed."""
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def make_output_path(self, prefix):
        """Build a unique timestamped TXT path: <prefix>_YYYYMMDD_HHMMSS.txt.

        If the name already exists, a numeric suffix _1, _2, ... is appended
        before the extension so that existing files are never overwritten.
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"{prefix}_{timestamp}"
        path = os.path.join(self.DEFAULT_OUTPUT_DIR, f"{base}.txt")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.DEFAULT_OUTPUT_DIR, f"{base}_{counter}.txt")
            counter += 1
        return path
