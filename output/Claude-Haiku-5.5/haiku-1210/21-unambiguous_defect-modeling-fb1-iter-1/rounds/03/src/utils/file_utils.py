"""File helpers: reading employee lists and saving TXT outputs."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading and writing helpers."""

    OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_lines(self, path):
        """Read a text file, trying several common encodings."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error

    def write_text(self, path, content):
        """Write text content (UTF-8) to path, creating directories if needed."""
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_timestamped_name(self, prefix, extension=".txt", when=None):
        """Build a file name such as lottery_report_20240101_120000.txt."""
        when = when or datetime.now()
        return f"{prefix}_{when:%Y%m%d_%H%M%S}{extension}"

    def save_timestamped_text(self, prefix, content):
        """Save content under OUTPUT_DIR with a unique timestamped name; return its path."""
        os.makedirs(self.OUTPUT_DIR, exist_ok=True)
        name = self.build_timestamped_name(prefix)
        path = os.path.join(self.OUTPUT_DIR, name)
        counter = 1
        stem, ext = os.path.splitext(name)
        while os.path.exists(path):
            path = os.path.join(self.OUTPUT_DIR, f"{stem}_{counter}{ext}")
            counter += 1
        return self.write_text(path, content)
