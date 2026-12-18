"""File access helpers used by the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Reads input files and writes text output files."""

    def __init__(self, output_dir="output"):
        self.output_dir = output_dir

    def read_lines(self, path):
        """Return all lines of a UTF-8 text file (BOM tolerated)."""
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read().splitlines()
        except UnicodeDecodeError:
            raise ValueError("文件编码错误，请使用UTF-8编码保存文件。")

    def write_text_file(self, path, content):
        """Write text content to path, creating directories as needed.

        Returns the absolute path of the written file.
        """
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_output_path(self, prefix):
        """Build a timestamped TXT file path: <prefix>_YYYYMMDD-HHMMSS.txt.

        If a file with that name already exists, a numeric suffix
        (_1, _2, ...) is appended so earlier saves are never overwritten.
        """
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = f"{prefix}_{timestamp}"
        path = os.path.join(self.output_dir, f"{base}.txt")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.output_dir, f"{base}_{counter}.txt")
            counter += 1
        return path
