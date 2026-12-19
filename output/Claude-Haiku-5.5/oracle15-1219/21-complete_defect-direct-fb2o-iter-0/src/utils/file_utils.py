"""File helper utilities: reading employee lists and saving TXT outputs."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading and TXT saving helpers."""

    PROJECT_PREFIX = "lottery"

    def __init__(self, output_dir="."):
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
        """Save text content to a timestamped TXT file and return its path.

        Filename format: lottery_{prefix}_{YYYYMMDD}_{HHMMSS}.txt
        The file is written to output_dir; the returned path is that filename
        joined with output_dir (just the filename when output_dir is ".").
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{self.PROJECT_PREFIX}_{prefix}_{timestamp}.txt"
        if self.output_dir in ("", "."):
            path = filename
        else:
            os.makedirs(self.output_dir, exist_ok=True)
            path = os.path.join(self.output_dir, filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return path
