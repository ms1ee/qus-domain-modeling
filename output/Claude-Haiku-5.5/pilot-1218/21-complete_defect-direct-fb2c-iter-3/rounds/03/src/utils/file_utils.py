"""File helper utilities: reading employee files and writing TXT outputs."""

import os
import time
from datetime import datetime


class FileUtils:
    """Provides file reading and writing helpers using only the standard library."""

    OUTPUT_DIR = "output"
    FILE_PREFIX = "LotteryResults"
    READ_ENCODINGS = ("utf-8-sig", "gbk", "gb18030")

    def file_exists(self, path):
        return bool(path) and os.path.isfile(path)

    def read_lines(self, path):
        """Read a text file and return its lines. Tries several common encodings."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"无法识别文件编码：{path}") from last_error

    def write_text(self, path, content):
        """Write text content (UTF-8) to path, creating parent directories if needed.

        Returns the absolute path of the written file.
        """
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_output_path(self, prefix=None):
        """Build a TXT file path named LotteryResults_YYYYMMDD_HHMMSS.txt in the output directory.

        If a file with that name already exists (e.g. results and report saved in the
        same second), the function waits for the next second so that no file is overwritten.
        """
        while True:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.OUTPUT_DIR, f"{self.FILE_PREFIX}_{stamp}.txt")
            if not os.path.exists(path):
                return path
            time.sleep(1.0)
