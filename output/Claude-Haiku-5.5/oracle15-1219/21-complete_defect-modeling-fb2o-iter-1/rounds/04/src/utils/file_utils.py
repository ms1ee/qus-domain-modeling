"""File reading and writing helpers."""
import os
import time
from datetime import datetime


class FileUtils:
    """Provides text file reading and writing utilities."""

    ENCODINGS = ("utf-8-sig", "utf-8", "gbk")

    def read_lines(self, path):
        """Read all lines of a text file, trying several common encodings."""
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as error:
                last_error = error
        raise ValueError("无法解码文件，请使用 UTF-8 或 GBK 编码") from last_error

    def write_text(self, path, content):
        """Write text content to a file in UTF-8 and return its absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def make_timestamped_path(self, prefix, directory="", extension=".txt"):
        """Build a timestamped file path with the fixed format <prefix>_YYYYMMDD_HHMMSS<ext>.

        The file is placed in the current working directory by default. If a file
        with the same timestamp already exists, wait one second and take a new
        timestamp, so the name format stays unchanged and no report is overwritten.
        """
        while True:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(directory, f"{prefix}_{stamp}{extension}")
            if not os.path.exists(path):
                return path
            time.sleep(1.0)
