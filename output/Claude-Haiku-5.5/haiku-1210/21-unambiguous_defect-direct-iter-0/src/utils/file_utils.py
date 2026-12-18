"""File helper utilities."""

import os
from datetime import datetime


class FileUtils:
    """Handles reading and writing text files and building file names."""

    DEFAULT_OUTPUT_DIR_NAME = "output"

    def __init__(self, base_dir=None):
        self.base_dir = base_dir or os.path.join(os.getcwd(), self.DEFAULT_OUTPUT_DIR_NAME)

    def read_text_lines(self, path):
        """Read a text file (UTF-8 with BOM or GBK) and return its lines."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read().splitlines()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as handle:
                return handle.read().splitlines()

    @staticmethod
    def timestamp():
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    def build_timestamped_filename(self, prefix, extension="txt"):
        return f"{prefix}_{self.timestamp()}.{extension}"

    def write_text_file(self, filename, content, directory=None):
        """Write content to a file without overwriting; returns the absolute path."""
        directory = directory or self.base_dir
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, filename)
        base, ext = os.path.splitext(path)
        counter = 1
        while os.path.exists(path):
            path = f"{base}_{counter}{ext}"
            counter += 1
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)
