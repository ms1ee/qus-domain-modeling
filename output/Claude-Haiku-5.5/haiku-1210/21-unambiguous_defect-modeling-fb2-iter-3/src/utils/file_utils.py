"""File system helpers: reading employee files and writing timestamped TXT files."""

import os
import time
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and timestamped path generation."""

    # Reports are written to a results directory (relative to the working directory).
    OUTPUT_DIRECTORY = "results"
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
        if directory:
            os.makedirs(directory, exist_ok=True)

    @staticmethod
    def file_exists(path):
        return os.path.exists(path)

    @staticmethod
    def timestamp_now():
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    def build_timestamped_path(self, prefix, extension="txt", directory=None):
        """Build an absolute path such as results/lottery_results_20240101_120000.txt.

        The name strictly follows the format <prefix>_YYYYMMDD_HHMMSS.<ext>.
        If a file with that name already exists, the function waits until the
        timestamp changes so that the format is kept and no file is overwritten.
        """
        directory = self.OUTPUT_DIRECTORY if directory is None else directory
        directory = os.path.abspath(directory) if directory else os.getcwd()
        while True:
            path = os.path.join(directory, f"{prefix}_{self.timestamp_now()}.{extension}")
            if not os.path.exists(path):
                return path
            time.sleep(0.2)
