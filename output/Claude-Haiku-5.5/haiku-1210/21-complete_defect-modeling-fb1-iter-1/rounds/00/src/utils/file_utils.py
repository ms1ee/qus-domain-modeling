"""File reading and writing helpers."""
import os
from datetime import datetime


class FileUtils:
    """Provides text file I/O and output path generation."""

    OUTPUT_DIR = "lottery_output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_file(self, path):
        """Read a text file, trying UTF-8 (with optional BOM) first, then GBK."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"Unsupported file encoding: {path}") from last_error

    def write_text_file(self, path, content):
        """Write text to a file (UTF-8 with BOM for Windows compatibility). Returns absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8-sig") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def generate_output_path(self, prefix):
        """Build a timestamped TXT output path inside the output directory."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.OUTPUT_DIR, f"{prefix}_{timestamp}.txt")

    def file_exists(self, path):
        return os.path.isfile(path)
