"""File reading, writing and naming helpers."""
import datetime
import os
import time


class FileUtils:
    """Helpers for reading the employee list and writing TXT reports."""

    OUTPUT_DIR = "output"

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or self.OUTPUT_DIR

    def read_lines(self, path):
        """Read a text file, trying UTF-8 (with BOM) first, then GBK."""
        try:
            with open(path, "r", encoding="utf-8-sig") as fh:
                return fh.read().splitlines()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as fh:
                return fh.read().splitlines()

    def write_text(self, path, content):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)

    def generate_filename(self, prefix):
        """Return a unique timestamped TXT path: <prefix>_YYYYMMDD_HHMMSS.txt.

        If a file with the same second-resolution timestamp already exists,
        the call waits until the next second so the name stays in the same
        format and no earlier file is overwritten.
        """
        os.makedirs(self.output_dir, exist_ok=True)
        while True:
            now = datetime.datetime.now()
            stamp = now.strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{prefix}_{stamp}.txt")
            if not os.path.exists(path):
                return path
            time.sleep(1.0 - (now.microsecond / 1_000_000.0) + 0.01)

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)
