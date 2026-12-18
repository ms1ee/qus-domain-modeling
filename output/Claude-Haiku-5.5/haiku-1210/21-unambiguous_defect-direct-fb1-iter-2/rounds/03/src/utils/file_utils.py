"""File reading/writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helper methods for reading and writing text files."""

    DEFAULT_OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_text(self, path):
        """Read a text file, trying common encodings (UTF-8 with/without BOM, GBK)."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError:
                continue
        raise ValueError(f"Unable to decode file (unsupported encoding): {path}")

    def write_text(self, path, content):
        """Write text content (UTF-8), creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(directory)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def ensure_directory(self, directory):
        if directory:
            os.makedirs(directory, exist_ok=True)
        return directory

    def make_timestamped_path(self, directory, prefix, extension):
        """Build a unique file path such as output/lottery_report_20240101_120000.txt."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"{prefix}_{stamp}"
        path = os.path.join(directory, base + extension)
        counter = 1
        while os.path.exists(path):
            path = os.path.join(directory, f"{base}_{counter}{extension}")
            counter += 1
        return path
