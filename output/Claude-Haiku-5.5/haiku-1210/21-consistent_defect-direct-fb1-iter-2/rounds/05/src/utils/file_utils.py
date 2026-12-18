import os
from datetime import datetime


class FileUtils:
    """File reading, writing and output-path helpers."""

    OUTPUT_DIR = ""  # save reports in the current working directory
    FILE_PREFIX = "LotteryResults"

    def read_lines(self, path):
        """Read all lines of a text/CSV file (UTF-8 with BOM, falling back to GBK)."""
        last_error = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"unable to decode file: {last_error}")

    def write_text(self, path, content):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def timestamp_filename(self, when=None):
        when = when or datetime.now()
        return f"{self.FILE_PREFIX}_{when:%Y%m%d_%H%M%S}.txt"

    def build_output_path(self, when=None):
        name = self.timestamp_filename(when)
        return os.path.join(self.OUTPUT_DIR, name) if self.OUTPUT_DIR else name

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)
