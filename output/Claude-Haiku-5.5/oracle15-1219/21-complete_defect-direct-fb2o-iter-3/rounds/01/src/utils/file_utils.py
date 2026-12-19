"""File access helpers: reading employee lists and writing TXT output."""

import os
from datetime import datetime


class FileUtils:
    DEFAULT_OUTPUT_DIR = "output"
    ENCODINGS = ("utf-8-sig", "utf-8", "gbk")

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
        """Return path unchanged if free, otherwise append _1, _2, ... before the extension."""
        if not os.path.exists(path):
            return path
        root, ext = os.path.splitext(path)
        counter = 1
        while True:
            candidate = f"{root}_{counter}{ext}"
            if not os.path.exists(candidate):
                return candidate
            counter += 1
