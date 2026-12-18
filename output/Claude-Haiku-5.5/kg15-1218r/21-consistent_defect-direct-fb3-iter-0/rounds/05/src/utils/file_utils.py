"""File helpers: reading employee files and saving timestamped result files."""

import datetime
import os
from typing import List, Optional


class FileUtils:
    """Provides file reading, writing and timestamped file naming utilities."""

    ENCODINGS = ("utf-8-sig", "gbk")
    FILE_PREFIX = "LotteryResults"

    def read_lines(self, path: str) -> List[str]:
        """Read all lines of a text/CSV file.

        Tries UTF-8 (with optional BOM) first and falls back to GBK.
        Raises FileNotFoundError if the file does not exist.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        last_error: Optional[Exception] = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise ValueError(f"Unable to decode file: {path}") from last_error

    def write_text(self, path: str, content: str) -> str:
        """Write text content to a file using UTF-8 encoding and return the path."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(directory)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def ensure_directory(self, directory: str) -> None:
        """Create the directory (and parents) if it does not exist."""
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def generate_filename(self, now: Optional[datetime.datetime] = None) -> str:
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        moment = now or datetime.datetime.now()
        return f"{self.FILE_PREFIX}_{moment.strftime('%Y%m%d_%H%M%S')}.txt"

    def save_timestamped_file(self, content: str, directory: str = ".",
                              now: Optional[datetime.datetime] = None) -> str:
        """Save content into a timestamped TXT file and return its path."""
        path = os.path.join(directory, self.generate_filename(now))
        return self.write_text(path, content)
