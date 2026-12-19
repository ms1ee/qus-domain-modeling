"""File helpers: reading employee lists and writing result files."""
import os
from datetime import datetime


class FileUtils:
    """Encapsulates file reading, writing and result file naming."""

    RESULT_FILE_PREFIX = "LotteryResults"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.getcwd()

    def read_text(self, path):
        """Return the lines of a text/CSV file, trying several encodings."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error

    def write_text(self, path, content):
        """Write text content to the given path using UTF-8."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def generate_result_file_name(self, now=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        now = now or datetime.now()
        return f"{self.RESULT_FILE_PREFIX}_{now:%Y%m%d_%H%M%S}.txt"

    def build_path(self, file_name):
        """Join the output directory with a file name."""
        return os.path.join(self.output_dir, file_name)

    def file_exists(self, path):
        return os.path.isfile(path)
