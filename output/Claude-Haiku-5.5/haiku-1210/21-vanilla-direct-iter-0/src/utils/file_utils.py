"""File helper utilities."""

import os
from datetime import datetime
from typing import Optional


class FileUtils:
    """Helpers for building result file names and writing text files."""

    RESULT_FILE_PREFIX = "LotteryResults"

    def build_result_filename(self, now: Optional[datetime] = None) -> str:
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        now = now or datetime.now()
        return f"{self.RESULT_FILE_PREFIX}_{now:%Y%m%d_%H%M%S}.txt"

    def write_text_file(self, path: str, content: str) -> str:
        """Write text content to path using UTF-8 encoding, creating folders if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def file_exists(self, path: str) -> bool:
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)
