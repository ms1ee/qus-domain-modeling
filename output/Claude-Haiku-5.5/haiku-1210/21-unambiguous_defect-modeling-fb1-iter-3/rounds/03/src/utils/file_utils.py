"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    DEFAULT_OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or self.DEFAULT_OUTPUT_DIR

    def read_text_lines(self, path):
        """Read a text/CSV file and return its lines. Raises FileNotFoundError if missing."""
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("unsupported file encoding")

    def build_timestamped_path(self, prefix, extension="txt", timestamp=None):
        stamp = (timestamp or datetime.now()).strftime("%Y%m%d_%H%M%S")
        base = f"{prefix}_{stamp}"
        path = os.path.join(self.output_dir, f"{base}.{extension}")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.output_dir, f"{base}_{counter}.{extension}")
            counter += 1
        return path

    def write_text(self, path, content):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def save_timestamped_text(self, prefix, content, extension="txt"):
        path = self.build_timestamped_path(prefix, extension)
        return self.write_text(path, content)
