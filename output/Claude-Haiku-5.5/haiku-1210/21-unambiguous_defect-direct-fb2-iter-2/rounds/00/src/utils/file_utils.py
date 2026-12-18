"""File reading/writing helpers."""

import datetime
import os


class FileUtils:
    """Provides file I/O helpers with encoding fallback and timestamped names."""

    DEFAULT_OUTPUT_DIR = "output"

    def read_lines(self, path):
        """Read a text file and return its lines (UTF-8 with BOM, falling back to GBK)."""
        with open(path, "rb") as fh:
            raw = fh.read()
        for encoding in ("utf-8-sig", "gbk"):
            try:
                return raw.decode(encoding).splitlines()
            except UnicodeDecodeError:
                continue
        raise OSError("无法识别文件编码，请使用 UTF-8 或 GBK 编码。")

    def write_text(self, path, content):
        """Write text (UTF-8) to path, creating directories if needed. Returns absolute path."""
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return os.path.abspath(path)

    def build_output_path(self, prefix, directory=None, now=None):
        """Build a unique timestamped file path, e.g. lottery_report_20240101_120000.txt."""
        directory = directory or self.DEFAULT_OUTPUT_DIR
        stamp = (now or datetime.datetime.now()).strftime("%Y%m%d_%H%M%S")
        path = os.path.join(directory, f"{prefix}_{stamp}.txt")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(directory, f"{prefix}_{stamp}_{counter}.txt")
            counter += 1
        return path
