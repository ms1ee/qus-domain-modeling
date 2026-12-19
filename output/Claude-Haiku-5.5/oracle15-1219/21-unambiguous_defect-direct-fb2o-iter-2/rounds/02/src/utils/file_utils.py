"""File helper utilities: reading employee lists and writing report files."""

import os
import time
from datetime import datetime


class FileUtils:
    """Provides text file reading and writing helpers."""

    DEFAULT_OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self):
        self.output_dir = os.path.join(os.getcwd(), self.DEFAULT_OUTPUT_DIR)

    def file_exists(self, path: str) -> bool:
        """Return True if the given path is an existing regular file."""
        return os.path.isfile(path)

    def read_text_lines(self, path: str) -> list:
        """Read a text file and return its lines.

        Tries UTF-8 (with optional BOM) first and falls back to GBK.
        Raises ValueError if no supported encoding can decode the file.
        """
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("unsupported file encoding")

    def ensure_directory(self, directory: str) -> None:
        """Create the directory (and parents) if it does not exist."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def build_timestamped_name(self, prefix: str, extension: str = ".txt",
                               when: datetime = None) -> str:
        """Build a file name such as lottery_report_20240101_120000.txt."""
        when = when or datetime.now()
        return f"{prefix}_{when.strftime('%Y%m%d_%H%M%S')}{extension}"

    def write_text(self, path: str, content: str) -> str:
        """Write text content (UTF-8) to path and return the absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute))
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def save_timestamped_text(self, prefix: str, content: str) -> str:
        """Save content into the output directory using a strict timestamped name.

        The name always follows <prefix>_YYYYMMDD_HHMMSS.txt. If a file with the
        same timestamp already exists, the method waits until the clock advances
        to the next second so that the name remains in the standard format.
        Returns the absolute path of the saved file.
        """
        while True:
            name = self.build_timestamped_name(prefix)
            path = os.path.join(self.output_dir, name)
            if not os.path.exists(path):
                return self.write_text(path, content)
            time.sleep(0.25)
