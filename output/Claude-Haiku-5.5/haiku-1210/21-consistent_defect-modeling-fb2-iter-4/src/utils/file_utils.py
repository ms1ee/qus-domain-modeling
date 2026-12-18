"""File reading and TXT export helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for reading employee files and writing result files."""

    ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_text(self, path):
        with open(path, "rb") as handle:
            data = handle.read()
        for encoding in self.ENCODINGS:
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("unsupported file encoding (use UTF-8 or GBK)")

    def write_text(self, path, content):
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8-sig") as handle:
            handle.write(content)
        return absolute

    def build_timestamp_file_name(self, when=None):
        when = when or datetime.now()
        return f"LotteryResults_{when.strftime('%Y%m%d_%H%M%S')}.txt"

    def save_text_file(self, content, directory=None, when=None):
        directory = directory or os.getcwd()
        path = os.path.join(directory, self.build_timestamp_file_name(when))
        return self.write_text(path, content)

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)
