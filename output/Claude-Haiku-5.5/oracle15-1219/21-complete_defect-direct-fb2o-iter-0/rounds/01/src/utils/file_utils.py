"""File helper utilities: reading employee lists and saving TXT outputs."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading and TXT saving helpers."""

    def __init__(self, output_dir="output"):
        self.output_dir = output_dir

    def read_lines(self, path):
        """Read a text file and return its lines.

        Tries UTF-8 (with optional BOM) first, then falls back to GBK,
        which is common for files exported from Chinese spreadsheet tools.
        Raises FileNotFoundError / OSError if the file cannot be read.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as f:
                    return f.readlines()
            except UnicodeDecodeError:
                continue
        raise OSError(f"无法解析文件编码：{path}")

    def save_text(self, content, prefix):
        """Save text content to a timestamped TXT file and return its absolute path.

        Filename format: {prefix}_{YYYYMMDD}_{HHMMSS}.txt
        If a file with that name already exists (saved within the same second),
        a numeric suffix {prefix}_{YYYYMMDD}_{HHMMSS}_{n}.txt is appended so that
        earlier outputs are never overwritten.
        """
        os.makedirs(self.output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"{prefix}_{timestamp}"
        path = os.path.join(self.output_dir, f"{base}.txt")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.output_dir, f"{base}_{counter}.txt")
            counter += 1
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return os.path.abspath(path)
