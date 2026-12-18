"""File helper utilities used across the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Thin wrapper around common file operations."""

    DEFAULT_OUTPUT_DIR = "output"

    def ensure_dir(self, directory):
        """Create a directory (including parents) if it does not exist."""
        os.makedirs(directory, exist_ok=True)
        return directory

    def read_text(self, path):
        """Read a text file. UTF-8 with optional BOM is accepted."""
        with open(path, "r", encoding="utf-8-sig") as file:
            return file.read()

    def write_text(self, path, content):
        """Write text content to a file and return its absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as file:
            file.write(content)
        return os.path.abspath(path)

    def file_exists(self, path):
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)

    def timestamp(self):
        """Return a filesystem-safe timestamp string."""
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    def build_output_path(self, prefix, directory=None):
        """Build a unique TXT output path such as output/prefix_YYYYmmdd_HHMMSS.txt."""
        directory = directory or self.DEFAULT_OUTPUT_DIR
        self.ensure_dir(directory)
        return os.path.join(directory, f"{prefix}_{self.timestamp()}.txt")
