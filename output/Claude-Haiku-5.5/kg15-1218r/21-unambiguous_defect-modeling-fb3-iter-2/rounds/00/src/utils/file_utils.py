"""File helpers: reading employee lists and saving timestamped TXT reports."""

import os
from datetime import datetime


class FileUtils:
    """Provides text file reading and writing utilities."""

    def __init__(self):
        self.output_dir = os.path.join(os.getcwd(), "output")

    def read_text_lines(self, path):
        """Read a text/CSV file and return its lines (UTF-8, BOM tolerant)."""
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read().splitlines()

    def write_text(self, path, content):
        """Write content to the given path, creating parent directories."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def build_timestamped_filename(self, prefix, when=None):
        """Build a file name such as lottery_result_20240101_120000.txt."""
        when = when or datetime.now()
        return f"{prefix}_{when:%Y%m%d_%H%M%S}.txt"

    def unique_path(self, path):
        """Return a path that does not yet exist by appending a counter if needed."""
        if not os.path.exists(path):
            return path
        base, ext = os.path.splitext(path)
        counter = 1
        while True:
            candidate = f"{base}_{counter}{ext}"
            if not os.path.exists(candidate):
                return candidate
            counter += 1

    def save_timestamped_text(self, prefix, content, when=None):
        """Save content into the output directory with a timestamped name. Returns the path."""
        filename = self.build_timestamped_filename(prefix, when)
        path = self.unique_path(os.path.join(self.output_dir, filename))
        self.write_text(path, content)
        return path
