"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for reading employee files and writing result files."""

    ENCODINGS = ("utf-8-sig", "gbk")
    RESULT_PREFIX = "LotteryResults_"

    def read_lines(self, path: str) -> list[str]:
        """Read a text file, trying UTF-8 (with optional BOM) and then GBK."""
        with open(path, "rb") as handle:
            raw = handle.read()

        text = None
        for encoding in self.ENCODINGS:
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise OSError("unsupported file encoding; please use UTF-8 or GBK")
        return text.splitlines()

    def write_text(self, path: str, content: str) -> str:
        """Write text content (UTF-8) to the given path and return the path."""
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def build_result_filename(self, when: datetime | None = None) -> str:
        """Build a file name of the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{self.RESULT_PREFIX}{when:%Y%m%d_%H%M%S}.txt"
