"""File reading, writing and output path helpers."""

import os
from datetime import datetime


class FileUtils:
    """Handles file input/output for the lottery system."""

    DEFAULT_OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_text(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error

    def write_text(self, path, content):
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def ensure_directory(self, directory):
        os.makedirs(directory, exist_ok=True)
        return directory

    def build_output_path(self, prefix, directory=None, extension=".txt"):
        directory = directory or self.DEFAULT_OUTPUT_DIR
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(directory, f"{prefix}_{timestamp}{extension}")

    def file_exists(self, path):
        return os.path.isfile(path)
