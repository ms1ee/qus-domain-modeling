"""File reading and writing helpers."""
import os
from datetime import datetime

DEFAULT_OUTPUT_DIR = "output"
READ_ENCODINGS = ("utf-8-sig", "gbk")


class FileUtils:
    """Reads employee files and writes TXT outputs."""

    def __init__(self, output_dir=DEFAULT_OUTPUT_DIR):
        self.output_dir = output_dir

    def read_lines(self, path):
        """Read a text file, trying UTF-8 (with BOM) first and GBK as a fallback."""
        last_error = None
        for encoding in READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error

    def write_text(self, path, content):
        """Write text (UTF-8), creating parent directories. Returns absolute path."""
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def make_timestamped_path(self, prefix):
        """Return an absolute path inside the output directory with a timestamp."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.abspath(os.path.join(self.output_dir, f"{prefix}_{stamp}.txt"))
