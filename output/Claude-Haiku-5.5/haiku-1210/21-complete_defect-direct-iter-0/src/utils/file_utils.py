import os
from datetime import datetime


class FileUtils:
    """File reading and writing helpers."""

    OUTPUT_DIR = "output"

    def read_lines(self, path):
        """Read a text file, trying UTF-8 (with BOM) first and GBK as fallback."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read().splitlines()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as handle:
                return handle.read().splitlines()

    def write_text(self, path, content):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_output_path(self, prefix, output_dir=OUTPUT_DIR):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(output_dir, f"{prefix}_{timestamp}.txt")

    def file_exists(self, path):
        return os.path.isfile(path)
