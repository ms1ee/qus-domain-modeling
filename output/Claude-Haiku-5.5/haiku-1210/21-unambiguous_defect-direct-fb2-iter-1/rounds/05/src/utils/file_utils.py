"""File reading and writing helpers."""

import datetime
import os


class FileUtils:
    """Utility class for reading input files and saving TXT reports."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_lines(self, path: str) -> list:
        """Read a text file and return its lines (UTF-8 with BOM, then GBK)."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"file not found: {path}")
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("unable to decode file (expected UTF-8 or GBK)")

    def write_text(self, path: str, content: str) -> str:
        """Write UTF-8 text, creating directories as needed. Returns the given path."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def build_timestamped_filename(self, prefix: str, now=None) -> str:
        """Build a file name such as lottery_result_2025-01-01_12-00-00.txt."""
        now = now or datetime.datetime.now()
        return f"{prefix}_{now:%Y-%m-%d_%H-%M-%S}.txt"

    def save_text_report(self, content: str, prefix: str, directory=None) -> str:
        """Save content as a timestamped TXT file in the current directory.

        Returns the file name (relative path) of the saved file.
        """
        filename = self.build_timestamped_filename(prefix)
        path = os.path.join(directory, filename) if directory else filename
        return self.write_text(path, content)
