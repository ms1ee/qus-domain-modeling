"""File helper utilities used across the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Provides simple, reusable file operations."""

    def ensure_directory(self, directory):
        """Create the directory (and parents) if it does not exist."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def file_exists(self, path):
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)

    def read_text(self, path):
        """Read a text file, tolerating a UTF-8 BOM."""
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read()

    def write_text(self, path, content):
        """Write text content to a file (UTF-8) and return its absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute))
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_timestamped_path(self, directory, prefix, extension="txt"):
        """Build a file path such as <directory>/<prefix>_YYYYmmdd_HHMMSS.<ext>."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(directory, f"{prefix}_{timestamp}.{extension}")
