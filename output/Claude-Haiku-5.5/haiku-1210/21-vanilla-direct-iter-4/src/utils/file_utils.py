"""File reading, writing and result file naming helpers."""

import datetime
import os


class FileUtils:
    """Helpers for reading employee lists and writing result files."""

    FILE_PREFIX = "LotteryResults"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_lines(self, path):
        """Read all lines of a text/CSV file. Raises OSError if it cannot be read."""
        if not os.path.isfile(path):
            raise OSError(f"文件不存在")
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise OSError("文件编码无法识别（请使用 UTF-8 或 GBK 编码）")

    def generate_result_filename(self, now=None):
        """Return file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        if now is None:
            now = datetime.datetime.now()
        return f"{self.FILE_PREFIX}_{now:%Y%m%d_%H%M%S}.txt"

    def write_text_file(self, path, content):
        """Write text (UTF-8) to path, creating parent directories. Returns absolute path."""
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)
