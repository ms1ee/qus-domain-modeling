"""File helpers: reading employee files and saving timestamped TXT results."""
from __future__ import annotations

import os
import time
from datetime import datetime


class FileUtils:
    """Standard-library file helpers used across the application."""

    OUTPUT_DIR = "output"
    DEFAULT_RESULT_PREFIX = "lottery_result"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_file(self, path: str) -> str:
        """Read a text file, trying UTF-8 (with optional BOM) first, then GBK.

        Raises FileNotFoundError if the file does not exist and OSError if the
        file cannot be decoded.
        """
        with open(path, "rb") as handle:
            data = handle.read()
        for encoding in self.READ_ENCODINGS:
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise OSError("unsupported text encoding")

    def write_text_file(self, path: str, content: str) -> str:
        """Write text content (UTF-8) to the given path, creating folders as needed."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_timestamped_name(self, prefix: str | None = None, extension: str = "txt",
                               moment: datetime | None = None) -> str:
        """Build a file name such as lottery_result_20240101_120000.txt.

        The extension may be given with or without a leading dot. A missing or
        empty prefix falls back to DEFAULT_RESULT_PREFIX.
        """
        prefix = (prefix or "").strip().rstrip("_") or self.DEFAULT_RESULT_PREFIX
        moment = moment or datetime.now()
        ext = str(extension or "txt").lstrip(".") or "txt"
        return f"{prefix}_{moment.strftime('%Y%m%d_%H%M%S')}.{ext}"

    def save_text_file(self, content: str, prefix: str | None = None,
                       directory: str | None = None) -> str:
        """Save content to a new timestamped TXT file and return its absolute path.

        If a file with the same timestamped name already exists, the method waits
        until the next second so that the name keeps the exact
        prefix_YYYYmmdd_HHMMSS.txt format instead of adding a suffix.
        """
        directory = directory or self.OUTPUT_DIR
        os.makedirs(directory, exist_ok=True)
        while True:
            name = self.build_timestamped_name(prefix, "txt")
            path = os.path.join(directory, name)
            if not os.path.exists(path):
                break
            time.sleep(0.25)
        return self.write_text_file(path, content)
