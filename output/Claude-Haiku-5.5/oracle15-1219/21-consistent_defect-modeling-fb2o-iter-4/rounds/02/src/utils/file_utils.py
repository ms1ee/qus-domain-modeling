import os
from datetime import datetime


class FileUtils:
    """Helper utilities for reading, writing and naming result files."""

    RESULT_PREFIX = "LotteryResults"

    def build_result_filename(self, now=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        if now is None:
            now = datetime.now()
        return f"{self.RESULT_PREFIX}_{now:%Y%m%d_%H%M%S}.txt"

    def build_result_path(self, directory=None, now=None):
        """Return the full path of a result file in the given directory (default: current directory)."""
        target_dir = directory if directory else os.getcwd()
        return os.path.join(target_dir, self.build_result_filename(now))

    def read_text(self, path):
        """Read a text file using UTF-8 (BOM tolerant)."""
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read()

    def write_text(self, path, content):
        """Write text content to a file using UTF-8."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def file_exists(self, path):
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)
