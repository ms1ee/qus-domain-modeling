"""File helpers: reading employee files and writing timestamped TXT reports."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading and writing helpers."""

    DEFAULT_OUTPUT_DIR = "output"
    ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir: str = DEFAULT_OUTPUT_DIR):
        self.output_dir = output_dir

    def read_lines(self, path: str) -> list:
        """Read a text/CSV file and return its lines.

        Tries UTF-8 (with optional BOM) first, then GBK.
        Raises FileNotFoundError if the file does not exist and
        ValueError if the encoding cannot be determined.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        with open(path, "rb") as handle:
            raw = handle.read()
        for encoding in self.ENCODINGS:
            try:
                text = raw.decode(encoding)
                return text.splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("Unsupported file encoding")

    def ensure_directory(self, directory: str) -> None:
        """Create a directory (and parents) if it does not exist."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def build_timestamped_path(self, prefix: str, extension: str = "txt",
                               when: datetime = None) -> str:
        """Build a unique output path such as output/lottery_report_20240101_120000.txt."""
        when = when or datetime.now()
        base = f"{prefix}_{when.strftime('%Y%m%d_%H%M%S')}"
        path = os.path.join(self.output_dir, f"{base}.{extension}")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.output_dir, f"{base}_{counter}.{extension}")
            counter += 1
        return path

    def write_text(self, path: str, content: str) -> str:
        """Write text content (UTF-8) to path and return the absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute))
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute
