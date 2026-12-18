import os
from datetime import datetime


class FileUtils:
    """File reading and result-file writing helpers."""

    RESULT_PREFIX = "LotteryResults_"
    RESULT_EXTENSION = ".txt"

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with BOM support) then GBK."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as handle:
                return handle.read()

    def write_text(self, path, content):
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def file_exists(self, path):
        return os.path.isfile(path)

    def generate_result_filename(self, when=None):
        when = when or datetime.now()
        return f"{self.RESULT_PREFIX}{when:%Y%m%d_%H%M%S}{self.RESULT_EXTENSION}"

    def write_result_file(self, content, when=None, directory=None):
        """Write the result TXT file and return its full path."""
        directory = directory or os.getcwd()
        filename = self.generate_result_filename(when)
        path = os.path.join(directory, filename)
        return self.write_text(path, content)
