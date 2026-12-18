"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for reading employee files and writing report files."""

    READ_ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_text(self, path):
        last_error = None
        for enc in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=enc) as f:
                    return f.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"无法识别文件编码：{path}") from last_error

    def write_text(self, path, content):
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_dir(directory)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return os.path.abspath(path)

    @staticmethod
    def ensure_dir(directory):
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    @staticmethod
    def build_filename(prefix, when=None):
        when = when or datetime.now()
        return f"{prefix}_{when:%Y%m%d_%H%M%S}.txt"

    def write_to_directory(self, content, directory, filename):
        path = os.path.join(directory, filename)
        return self.write_text(path, content)
