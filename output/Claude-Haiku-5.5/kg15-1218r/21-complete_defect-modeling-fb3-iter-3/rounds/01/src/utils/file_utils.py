"""File handling helpers used by the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Provides text file reading, writing and output path helpers."""

    def __init__(self, output_dir="output"):
        self.output_dir = output_dir

    def read_text_lines(self, path):
        """Read a text file and return its lines (without line terminators)."""
        with open(path, "r", encoding="utf-8-sig") as file:
            return file.read().splitlines()

    def write_text(self, path, content):
        """Write text content to the given path, creating directories as needed.

        Returns the absolute path of the written file.
        """
        absolute_path = os.path.abspath(path)
        directory = os.path.dirname(absolute_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute_path, "w", encoding="utf-8") as file:
            file.write(content)
        return absolute_path

    def build_output_path(self, prefix):
        """Build a timestamped TXT output path inside the output directory."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_name = f"{prefix}_{timestamp}.txt"
        return os.path.join(self.output_dir, file_name)

    def file_exists(self, path):
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)
