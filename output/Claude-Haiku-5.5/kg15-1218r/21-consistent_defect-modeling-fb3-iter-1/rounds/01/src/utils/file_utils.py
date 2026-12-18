"""File and path helpers."""

import os
from datetime import datetime


class FileUtils:
    """Reads employee list files and writes result files."""

    DEFAULT_OUTPUT_DIR = "results"
    ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir=None):
        self.output_dir = output_dir if output_dir is not None else self.DEFAULT_OUTPUT_DIR

    def now(self):
        return datetime.now()

    def read_text_lines(self, path):
        """Read a text file, trying UTF-8 (with optional BOM) and then GBK."""
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error

    def build_result_path(self, now=None):
        """Return output path formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        now = now if now is not None else self.now()
        file_name = "LotteryResults_{}.txt".format(now.strftime("%Y%m%d_%H%M%S"))
        return os.path.join(self.output_dir, file_name)

    def write_text(self, path, content):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path
