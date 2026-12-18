"""File helper functions: reading employee files and writing result reports."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and timestamped file naming helpers."""

    FILENAME_PREFIX = "LotteryResults"

    def read_lines(self, path: str) -> list:
        """Read all lines of a text/CSV file. A UTF-8 BOM (e.g. from Excel) is removed."""
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read().splitlines()

    def write_text(self, path: str, content: str) -> str:
        """Write text content (UTF-8) to path, creating parent directories if needed.

        Returns the absolute path of the written file.
        """
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def generate_filename(self, when: datetime = None) -> str:
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{self.FILENAME_PREFIX}_{when.strftime('%Y%m%d_%H%M%S')}.txt"

    def build_output_path(self, directory: str = None, when: datetime = None) -> str:
        """Return the full path of a timestamped result file inside directory."""
        directory = directory or os.getcwd()
        return os.path.join(directory, self.generate_filename(when))

    def file_exists(self, path: str) -> bool:
        """Return True if path points to an existing file."""
        return os.path.isfile(path)
