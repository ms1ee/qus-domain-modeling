"""File reading and writing helpers."""

import os
from datetime import datetime

RESULT_PREFIX = "LotteryResults_"


class FileUtils:
    """File operations used by the employee list and result export."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.getcwd()

    def read_lines(self, path):
        """Read a text file, trying UTF-8 (with BOM) first and GBK as fallback."""
        last_error = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as error:
                last_error = error
        raise ValueError(f"文件编码无法识别：{last_error}")

    def write_text(self, path, content):
        """Write UTF-8 text, creating parent directories if needed. Returns absolute path."""
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_result_filename(self, now=None):
        moment = now or datetime.now()
        return f"{RESULT_PREFIX}{moment:%Y%m%d_%H%M%S}.txt"

    def build_result_path(self, now=None):
        return os.path.join(self.output_dir, self.build_result_filename(now))

    def file_exists(self, path):
        return os.path.isfile(path)
