"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and result-file naming helpers."""

    RESULT_PREFIX = "LotteryResults"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_file(self, path: str) -> list[str]:
        """Read a text file and return its lines.

        Tries UTF-8 (with optional BOM) first, then GBK.
        Raises FileNotFoundError if the file does not exist and
        ValueError if the encoding cannot be recognised.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("Unable to decode file. Please use UTF-8 or GBK encoding.")

    def generate_result_filename(self, now: datetime | None = None) -> str:
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now if now is not None else datetime.now()
        return f"{self.RESULT_PREFIX}_{current.strftime('%Y%m%d_%H%M%S')}.txt"

    def write_text_file(self, path: str, content: str) -> str:
        """Write text content to the given path (UTF-8) and return the path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def save_results_file(self, content: str, directory: str = ".",
                          now: datetime | None = None) -> str:
        """Save content as a timestamped result file and return its path.

        If a file with the same name already exists, a numeric suffix is added
        so that previous results are never overwritten.
        """
        filename = self.generate_result_filename(now)
        path = os.path.join(directory, filename)
        base, ext = os.path.splitext(path)
        counter = 1
        while os.path.exists(path):
            path = f"{base}_{counter}{ext}"
            counter += 1
        return self.write_text_file(path, content)
