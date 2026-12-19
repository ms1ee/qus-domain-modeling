"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for reading text files and writing output files."""

    DEFAULT_OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.path.join(os.getcwd(), self.DEFAULT_OUTPUT_DIR)

    def read_lines(self, path):
        """Read a text file and return its lines without line terminators."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as f:
                    return [line.rstrip("\r\n") for line in f]
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error

    def ensure_dir(self, directory):
        os.makedirs(directory, exist_ok=True)
        return directory

    def write_text(self, path, content):
        """Write text content (UTF-8) and return the absolute path."""
        abs_path = os.path.abspath(path)
        self.ensure_dir(os.path.dirname(abs_path))
        with open(abs_path, "w", encoding="utf-8") as f:
            f.write(content)
        return abs_path

    def build_output_path(self, prefix, extension="txt"):
        """Build a timestamped file path inside the output directory."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.{extension}")

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)
