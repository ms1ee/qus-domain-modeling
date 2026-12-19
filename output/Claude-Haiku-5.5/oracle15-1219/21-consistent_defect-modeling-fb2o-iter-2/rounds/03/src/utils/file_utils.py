import os
from datetime import datetime

RESULT_FILE_PREFIX = "LotteryResults_"
RESULT_FILE_TIME_FORMAT = "%Y%m%d_%H%M%S"


class FileUtils:
    """File reading, writing and result file naming helpers."""

    def read_text(self, path):
        """Read a text file. UTF-8 (with optional BOM) is tried first, then GBK."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as handle:
                return handle.read()

    def write_text(self, path, content):
        """Write text to a file (UTF-8). Returns the absolute path written."""
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_result_file_name(self, when=None):
        """Return a name like LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{RESULT_FILE_PREFIX}{when.strftime(RESULT_FILE_TIME_FORMAT)}.txt"

    def build_result_file_path(self, directory=None, when=None):
        """Return the full path for a new result file."""
        directory = directory or os.getcwd()
        return os.path.join(directory, self.build_result_file_name(when))

    def file_exists(self, path):
        return os.path.isfile(path)
