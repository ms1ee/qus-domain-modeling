"""File reading and writing helpers."""

import datetime
import os


class FileUtils:
    """Utility class for reading input files and saving TXT reports."""

    DEFAULT_REPORT_DIR = "reports"
    ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_lines(self, path: str) -> list:
        """Read a text file and return its lines.

        Tries UTF-8 (with optional BOM) first, then GBK.
        Raises FileNotFoundError if the file does not exist and
        ValueError if the file cannot be decoded.
        """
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
        """Write text content to a UTF-8 file, creating directories as needed.

        Returns the absolute path of the written file.
        """
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_timestamped_filename(self, prefix: str, now=None) -> str:
        """Build a file name such as lottery_report_20240101_120000.txt."""
        now = now or datetime.datetime.now()
        return f"{prefix}_{now:%Y%m%d_%H%M%S}.txt"

    def save_text_report(self, content: str, prefix: str, directory=None) -> str:
        """Save content as a timestamped TXT file and return its path."""
        directory = directory or self.DEFAULT_REPORT_DIR
        os.makedirs(directory, exist_ok=True)
        filename = self.build_timestamped_filename(prefix)
        path = os.path.join(directory, filename)
        counter = 1
        base, ext = os.path.splitext(path)
        while os.path.exists(path):
            path = f"{base}_{counter}{ext}"
            counter += 1
        return self.write_text(path, content)
