"""File helper utilities used across the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and naming helpers."""

    def __init__(self, base_dir=None):
        self.base_dir = base_dir or os.getcwd()

    def file_exists(self, path):
        return os.path.isfile(path)

    def read_text(self, path):
        """Read a UTF-8 text file (a leading BOM is stripped automatically)."""
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read()

    def write_text(self, path, content):
        """Write text content to a UTF-8 file, creating parent folders if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def generate_timestamped_filename(self, prefix, extension, now=None):
        """Create a file name such as lottery_report_20240101_120000.txt."""
        current = now or datetime.now()
        extension = extension.lstrip(".")
        return f"{prefix}_{current.strftime('%Y%m%d_%H%M%S')}.{extension}"

    def build_unique_path(self, filename):
        """Return an absolute path inside base_dir that does not overwrite an existing file."""
        base, ext = os.path.splitext(filename)
        path = os.path.join(self.base_dir, filename)
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.base_dir, f"{base}_{counter}{ext}")
            counter += 1
        return os.path.abspath(path)
