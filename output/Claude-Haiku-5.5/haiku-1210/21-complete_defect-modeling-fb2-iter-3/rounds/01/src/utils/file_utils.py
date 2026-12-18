"""File access helpers: reading employee lists and writing TXT outputs."""

import os
from datetime import datetime

DEFAULT_OUTPUT_DIR = "output"


class FileUtils:
    """Provides simple, standard-library based file operations."""

    def read_lines(self, path):
        """Read all lines from a text file.

        UTF-8 (with optional BOM) is tried first, GBK is used as a fallback
        because CSV files exported from spreadsheet tools on Windows are often
        encoded that way.
        """
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在: {path}")
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read().splitlines()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as handle:
                return handle.read().splitlines()

    def write_text(self, path, content):
        """Write text content (UTF-8) to the given path, creating folders if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def timestamped_path(self, prefix, extension="txt", directory=DEFAULT_OUTPUT_DIR):
        """Build a unique output file path such as output/prefix_20240101_120000.txt."""
        filename = f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}.{extension}"
        return os.path.join(directory, filename)
