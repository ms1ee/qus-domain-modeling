"""File reading and writing helpers."""

import os
import time
from datetime import datetime


class FileUtils:
    """Common file operations used by the lottery system."""

    DEFAULT_OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or self.DEFAULT_OUTPUT_DIR

    def read_text_lines(self, path):
        """Read a text/CSV file, trying UTF-8 (with BOM) then GBK."""
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                raise ValueError(f"无法读取文件：{exc}") from exc
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码保存文件。")

    def ensure_dir(self, directory):
        os.makedirs(directory, exist_ok=True)
        return directory

    def write_text(self, path, content):
        """Write text content as UTF-8, creating parent directories. Returns absolute path."""
        abs_path = os.path.abspath(path)
        self.ensure_dir(os.path.dirname(abs_path))
        with open(abs_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return abs_path

    def make_output_path(self, prefix):
        """
        Create a TXT path inside the output directory with the strict format
        <prefix>_YYYYMMDD_HHMMSS.txt.

        If a file with that name already exists (two saves in the same second),
        wait until the clock advances so the timestamp changes, rather than
        adding a suffix that would break the filename format. Earlier files are
        never overwritten.
        """
        while True:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{prefix}_{timestamp}.txt")
            if not os.path.exists(path):
                return path
            time.sleep(0.1)
