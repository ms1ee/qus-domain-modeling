"""File helpers: reading employee lists and saving TXT result files."""

import os
from datetime import datetime
from typing import List, Optional


class FileUtils:
    """Reads text files and writes timestamped result files."""

    RESULT_PREFIX = "LotteryResults"
    READ_ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_text(self, path: str) -> str:
        """Read a text file, trying several common encodings.

        Raises OSError if the file cannot be opened or decoded.
        """
        last_error: Optional[Exception] = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise OSError(f"Unable to decode file: {path}") from last_error

    def read_lines(self, path: str) -> List[str]:
        """Return the lines of a text file without line terminators."""
        return self.read_text(path).splitlines()

    def write_text(self, path: str, content: str) -> str:
        """Write text content to the given path using UTF-8 and return the absolute path."""
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def generate_result_filename(self, now: Optional[datetime] = None) -> str:
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        moment = now if now is not None else datetime.now()
        return f"{self.RESULT_PREFIX}_{moment:%Y%m%d_%H%M%S}.txt"

    def save_result_file(
        self,
        content: str,
        directory: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> str:
        """Save result content as a timestamped TXT file and return its path."""
        target_dir = directory if directory else os.getcwd()
        os.makedirs(target_dir, exist_ok=True)
        path = os.path.join(target_dir, self.generate_result_filename(now))
        return self.write_text(path, content)
