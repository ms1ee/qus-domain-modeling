"""File helpers: reading employee lists and writing result files."""
import os
from datetime import datetime


class FileUtils:
    """Common file operations used by the lottery system."""

    RESULT_PREFIX = "LotteryResults"
    ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_lines(self, path):
        """Read a text file and return its lines.

        UTF-8 (with optional BOM) is tried first, then GBK for files saved
        by Chinese spreadsheet tools.
        """
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error

    def write_text(self, path, content):
        """Write text content to a UTF-8 file, creating parent folders if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def build_result_file_name(self, when=None):
        """Return the file name LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when if when is not None else datetime.now()
        return f"{self.RESULT_PREFIX}_{when:%Y%m%d_%H%M%S}.txt"

    def build_result_path(self, directory=None, when=None):
        """Return the full path for a new result file."""
        directory = directory if directory else os.getcwd()
        return os.path.join(directory, self.build_result_file_name(when))

    def file_exists(self, path):
        return os.path.isfile(path)
