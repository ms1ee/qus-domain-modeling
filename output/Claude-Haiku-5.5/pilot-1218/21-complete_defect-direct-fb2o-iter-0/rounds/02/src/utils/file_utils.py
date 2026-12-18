"""File reading and writing helpers."""

import os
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
        Create a timestamped TXT path inside the output directory.

        Format: <prefix>_YYYYMMDD_HHMMSS.txt. If that file already exists
        (e.g. two saves in the same second), a numeric suffix _1, _2, ...
        is appended before the extension so earlier files are never overwritten.
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.path.join(self.output_dir, f"{prefix}_{timestamp}")
        path = f"{base}.txt"
        counter = 1
        while os.path.exists(path):
            path = f"{base}_{counter}.txt"
            counter += 1
        return path
