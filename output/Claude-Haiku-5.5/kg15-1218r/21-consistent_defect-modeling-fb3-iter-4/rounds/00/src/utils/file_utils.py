"""File helpers: reading employee lists, writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading/writing and result file naming."""

    ENCODINGS = ("utf-8-sig", "gbk")
    RESULT_FILE_PREFIX = "LotteryResults"

    def read_lines(self, path):
        """Read a text file and return its lines, trying several encodings."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text(self, path, content):
        """Write text content (UTF-8) to the given path and return its absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_result_file_name(self, when=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{self.RESULT_FILE_PREFIX}_{when:%Y%m%d_%H%M%S}.txt"

    def build_result_path(self, directory=None, when=None):
        """Return the full path for a new result file in the given directory."""
        return os.path.join(directory or os.getcwd(), self.build_result_file_name(when))
