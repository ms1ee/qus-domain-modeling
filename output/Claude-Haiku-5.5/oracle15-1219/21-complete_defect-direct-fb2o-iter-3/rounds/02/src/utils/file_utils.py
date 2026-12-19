"""File access helpers: reading employee lists and writing TXT output."""

import os
import re
import time
from datetime import datetime


class FileUtils:
    DEFAULT_OUTPUT_DIR = "output"
    ENCODINGS = ("utf-8-sig", "utf-8", "gbk")
    TIMESTAMP_PATTERN = re.compile(r"\d{8}_\d{6}")

    def file_exists(self, path):
        return os.path.isfile(path)

    def read_lines(self, path):
        """Read a text/CSV file and return its lines. Tries several common encodings."""
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在: {path}")
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件。")

    def ensure_dir(self, directory):
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path, content):
        """Write text content (UTF-8) to path, creating directories if needed. Returns absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_dir(os.path.dirname(absolute))
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_timestamped_path(self, prefix, directory=DEFAULT_OUTPUT_DIR, extension=".txt"):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(directory, f"{prefix}_{timestamp}{extension}")

    def unique_path(self, path):
        """
        Return path unchanged if it is free. If it already exists (same-second collision),
        wait for the clock to advance and regenerate the timestamp, keeping the
        <prefix>_YYYYMMDD_HHMMSS.txt format intact.
        """
        candidate = path
        while os.path.exists(candidate):
            time.sleep(0.2)
            new_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            candidate = self.TIMESTAMP_PATTERN.sub(new_stamp, path, count=1)
        return candidate
