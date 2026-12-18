"""File system helpers: reading employee files and writing timestamped TXT files."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and timestamped path generation."""

    OUTPUT_DIRECTORY = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_lines(self, path):
        """Read a text file, trying UTF-8 first and GBK as a fallback."""
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise OSError(f"Unable to decode file (expected UTF-8 or GBK): {path}")

    def write_text(self, path, content):
        """Write text content (UTF-8), creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(directory)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    @staticmethod
    def ensure_directory(directory):
        os.makedirs(directory, exist_ok=True)

    @staticmethod
    def file_exists(path):
        return os.path.exists(path)

    @staticmethod
    def timestamp_now():
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    def build_timestamped_path(self, prefix, extension="txt", directory=None):
        """Build a unique path such as output/lottery_result_20240101_120000.txt."""
        directory = directory or self.OUTPUT_DIRECTORY
        base = f"{prefix}_{self.timestamp_now()}"
        path = os.path.join(directory, f"{base}.{extension}")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(directory, f"{base}_{counter}.{extension}")
            counter += 1
        return path
