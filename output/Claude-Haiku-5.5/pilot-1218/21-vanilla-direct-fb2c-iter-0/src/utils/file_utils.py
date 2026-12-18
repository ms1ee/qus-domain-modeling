"""File input/output helpers used by the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Reads and writes text files and builds timestamped result file names."""

    ENCODINGS = ("utf-8-sig", "gbk")
    RESULT_PREFIX = "LotteryResults"

    def read_text_lines(self, path):
        """Return the lines of a text file.

        Raises FileNotFoundError if the file does not exist and ValueError if
        the content cannot be decoded with any supported encoding.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码。")

    def write_text_file(self, path, content):
        """Write text content (UTF-8) to path, creating directories if needed.

        Returns the absolute path of the written file.
        """
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_result_filename(self, now=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now or datetime.now()
        return f"{self.RESULT_PREFIX}_{current.strftime('%Y%m%d_%H%M%S')}.txt"
