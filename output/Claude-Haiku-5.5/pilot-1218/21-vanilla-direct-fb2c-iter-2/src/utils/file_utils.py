"""File helpers: reading employee files and writing result files."""
import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and result file naming helpers."""

    RESULT_PREFIX = "LotteryResults"

    def __init__(self, base_dir=None):
        self.base_dir = base_dir or os.getcwd()

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)

    def read_lines(self, path):
        """Read a text file, trying UTF-8 (with BOM support) and then GBK."""
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise OSError(f"无法解码文件：{path}")

    def write_text(self, path, content):
        """Write text content (UTF-8) to path, creating directories as needed.

        Returns the absolute path of the written file.
        """
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def generate_result_filename(self, now=None):
        """Return file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now or datetime.now()
        return f"{self.RESULT_PREFIX}_{current.strftime('%Y%m%d_%H%M%S')}.txt"

    def build_result_path(self, now=None):
        """Return the full path of a new result file inside base_dir."""
        return os.path.join(self.base_dir, self.generate_result_filename(now))
