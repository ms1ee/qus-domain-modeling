"""File handling helpers: reading employee lists and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and naming helpers."""

    ENCODINGS = ("utf-8-sig", "gbk")
    RESULT_FILE_PREFIX = "LotteryResults"

    def read_lines(self, path: str) -> list:
        """Read all lines of a text file, trying several common encodings."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"Unable to decode file {path}: {last_error}")

    def write_text(self, path: str, content: str) -> None:
        """Write text content (UTF-8) to the given path, creating folders if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def make_timestamp_filename(self, now: datetime = None, directory: str = None) -> str:
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now or datetime.now()
        name = current.strftime(f"{self.RESULT_FILE_PREFIX}_%Y%m%d_%H%M%S.txt")
        return os.path.join(directory, name) if directory else name

    def file_exists(self, path: str) -> bool:
        """Return True if the path points to an existing file."""
        return os.path.isfile(path)
