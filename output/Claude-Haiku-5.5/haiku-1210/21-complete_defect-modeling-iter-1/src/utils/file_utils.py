"""File helper functions: reading, writing and output path generation."""

import os
from datetime import datetime


class FileUtils:
    """Provides file-related helpers used across the application."""

    DEFAULT_OUTPUT_DIR = "output"

    def __init__(self, output_dir=None):
        if output_dir is None:
            output_dir = os.path.join(os.getcwd(), self.DEFAULT_OUTPUT_DIR)
        self.output_dir = output_dir

    def read_text(self, path):
        """Read a text file and return its lines (BOM and GBK encodings supported)."""
        last_error = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise ValueError(f"无法解析文件编码: {last_error}")

    def write_text(self, path, content):
        """Write text content to a file (UTF-8 with BOM for compatibility) and return its absolute path."""
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8-sig", newline="\n") as handle:
            handle.write(content)
        return absolute

    def build_timestamped_path(self, prefix):
        """Build a timestamped TXT file path inside the output directory."""
        filename = f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}.txt"
        return os.path.join(self.output_dir, filename)

    def file_exists(self, path):
        return os.path.isfile(path)
