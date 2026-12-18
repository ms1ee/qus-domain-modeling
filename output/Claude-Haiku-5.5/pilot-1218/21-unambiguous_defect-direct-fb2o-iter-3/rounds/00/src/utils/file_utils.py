"""File reading, writing and naming helpers."""
import datetime
import os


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
        """Return a timestamped TXT path inside the output directory."""
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"{prefix}_{stamp}"
        path = os.path.join(self.output_dir, base + ".txt")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.output_dir, f"{base}_{counter}.txt")
            counter += 1
        return path

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)
