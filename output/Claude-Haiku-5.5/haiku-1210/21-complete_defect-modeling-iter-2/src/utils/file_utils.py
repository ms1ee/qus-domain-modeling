"""File helper utilities used across the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Provides reading, writing and output path helpers."""

    DEFAULT_OUTPUT_DIR_NAME = "output"

    def __init__(self, base_dir=None):
        self.base_dir = base_dir or os.path.join(os.getcwd(), self.DEFAULT_OUTPUT_DIR_NAME)

    def read_lines(self, path):
        """Read a text file and return its lines.

        Tries UTF-8 (with optional BOM) first, then GBK for files saved by
        spreadsheet tools in Chinese locales.
        """
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError(f"无法识别文件编码：{path}")

    def ensure_directory(self, directory):
        """Create a directory (including parents) if it does not exist."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path, content):
        """Write text content to a file encoded as UTF-8."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(directory)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def build_output_path(self, prefix, extension="txt", timestamp=None):
        """Build a unique timestamped output path inside the base directory."""
        moment = timestamp or datetime.now()
        stamp = moment.strftime("%Y%m%d_%H%M%S")
        base = os.path.join(self.base_dir, f"{prefix}_{stamp}")
        path = f"{base}.{extension}"
        counter = 1
        while os.path.exists(path):
            path = f"{base}_{counter}.{extension}"
            counter += 1
        return path

    @staticmethod
    def file_exists(path):
        """Return True when the given path is an existing file."""
        return os.path.isfile(path)
