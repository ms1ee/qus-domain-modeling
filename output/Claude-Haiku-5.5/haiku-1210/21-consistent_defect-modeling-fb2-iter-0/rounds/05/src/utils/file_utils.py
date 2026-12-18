"""File helper functions: reading employee files and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and result file naming helpers."""

    RESULT_FILE_PREFIX = "LotteryResults"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir="."):
        self._output_dir = output_dir

    @property
    def output_dir(self):
        return self._output_dir

    def read_text_lines(self, path):
        """Read a text file and return its lines. Tries UTF-8 first, then GBK."""
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise ValueError(f"unable to decode file ({last_error})")

    def write_text(self, path, content):
        """Write text content to the given path, creating parent folders if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def generate_result_filename(self, now=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        if now is None:
            now = datetime.now()
        return f"{self.RESULT_FILE_PREFIX}_{now:%Y%m%d_%H%M%S}.txt"

    def build_result_path(self, now=None):
        """Return the full path for a new result file in the output directory."""
        return os.path.join(self._output_dir, self.generate_result_filename(now))

    def file_exists(self, path):
        return os.path.isfile(path)
