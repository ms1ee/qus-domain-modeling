"""File helpers: reading employee files, writing result files, naming results."""

import os
from datetime import datetime


class FileUtils:
    """Common file operations used by the lottery system."""

    RESULT_FILE_PREFIX = "LotteryResults_"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_lines(self, path):
        """Read a text file, trying UTF-8 (with BOM) first and GBK as fallback."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as error:
                last_error = error
        raise OSError(f"无法解码文件: {path}") from last_error

    def write_text(self, path, content):
        """Write text content as UTF-8, creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def generate_result_filename(self, moment=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        moment = moment or datetime.now()
        return f"{self.RESULT_FILE_PREFIX}{moment.strftime('%Y%m%d_%H%M%S')}.txt"

    def unique_path(self, directory, filename):
        """Return a path inside directory that does not overwrite an existing file."""
        base, ext = os.path.splitext(filename)
        path = os.path.join(directory, filename)
        counter = 1
        while os.path.exists(path):
            path = os.path.join(directory, f"{base}_{counter}{ext}")
            counter += 1
        return path

    def file_exists(self, path):
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)
