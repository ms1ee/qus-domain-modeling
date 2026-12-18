"""File reading, writing and naming helpers."""

from __future__ import annotations

import datetime
import os
from typing import Optional


class FileUtils:
    """Helpers for reading employee files and saving result files."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_file(self, path: str) -> str:
        """Read a text file, trying UTF-8 first and falling back to GBK.

        Raises OSError if the file cannot be read.
        """
        last_error: Optional[Exception] = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise OSError(f"Unable to decode file: {path}") from last_error

    def write_text_file(self, path: str, content: str) -> str:
        """Write text content to the given path (UTF-8) and return the path."""
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def generate_result_filename(self, when: Optional[datetime.datetime] = None) -> str:
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.datetime.now()
        return when.strftime("LotteryResults_%Y%m%d_%H%M%S.txt")

    def save_results(self, content: str, directory: Optional[str] = None) -> str:
        """Save result content as a timestamped TXT file and return its path."""
        directory = directory or os.getcwd()
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, self.generate_result_filename())
        return self.write_text_file(path, content)
