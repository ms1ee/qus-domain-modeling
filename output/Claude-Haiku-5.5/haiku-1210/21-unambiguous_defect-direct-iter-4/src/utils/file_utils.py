"""File helper utilities: timestamped file names, writing and reading text files."""
from __future__ import annotations

import datetime
import os
from typing import Optional


class FileUtils:
    """Helpers for saving and reading text files."""

    DEFAULT_OUTPUT_DIR = "output"

    def __init__(self, output_dir: Optional[str] = None) -> None:
        self.output_dir = output_dir or self.DEFAULT_OUTPUT_DIR

    def ensure_directory(self, directory: str) -> None:
        """Create the directory (and parents) if it does not exist."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def build_timestamped_filename(
        self,
        prefix: str,
        now: Optional[datetime.datetime] = None,
        extension: str = "txt",
    ) -> str:
        """Return a file name such as 'lottery_report_20240101_120000.txt'."""
        now = now or datetime.datetime.now()
        return f"{prefix}_{now:%Y%m%d_%H%M%S}.{extension}"

    def unique_path(self, directory: str, filename: str) -> str:
        """Return a path inside directory that does not exist yet."""
        base, ext = os.path.splitext(filename)
        path = os.path.join(directory, filename)
        counter = 1
        while os.path.exists(path):
            path = os.path.join(directory, f"{base}_{counter}{ext}")
            counter += 1
        return path

    def write_text(self, path: str, content: str) -> str:
        """Write text (UTF-8) to path and return the absolute path."""
        abs_path = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(abs_path))
        with open(abs_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return abs_path

    def save_timestamped_text(
        self,
        prefix: str,
        content: str,
        directory: Optional[str] = None,
    ) -> str:
        """Save content into a timestamped TXT file and return its path."""
        target_dir = directory or self.output_dir
        self.ensure_directory(target_dir)
        filename = self.build_timestamped_filename(prefix)
        path = self.unique_path(target_dir, filename)
        return self.write_text(path, content)

    def read_text(self, path: str) -> str:
        """Read a text file, trying UTF-8 first and GBK as a fallback."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as handle:
                return handle.read()
