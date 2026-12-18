"""File handling helpers used across the lottery system."""

import datetime
import os


class FileUtils:
    """Thin wrapper around common file operations."""

    REPORT_PREFIX = "LotteryResults"

    def file_exists(self, path: str) -> bool:
        return os.path.isfile(path)

    def read_text(self, path: str) -> str:
        """Read a text file. Tries UTF-8 (with BOM support) first, then GBK."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as handle:
                return handle.read()

    def read_lines(self, path: str) -> list:
        return self.read_text(path).splitlines()

    def ensure_parent_dir(self, path: str) -> None:
        directory = os.path.dirname(os.path.abspath(path))
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path: str, content: str) -> str:
        self.ensure_parent_dir(path)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_timestamp_filename(self, now: datetime.datetime = None) -> str:
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        if now is None:
            now = datetime.datetime.now()
        return f"{self.REPORT_PREFIX}_{now:%Y%m%d_%H%M%S}.txt"
