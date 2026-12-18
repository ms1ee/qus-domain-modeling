"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for reading employee lists and writing TXT reports."""

    DEFAULT_OUTPUT_DIR = "output"

    def ensure_directory(self, directory):
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        return directory

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with BOM) first and GBK as a fallback."""
        last_error = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error

    def write_text(self, path, content):
        """Write UTF-8 text, creating parent directories. Returns the absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute))
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_timestamped_path(self, prefix, directory=None, extension="txt"):
        directory = directory or self.DEFAULT_OUTPUT_DIR
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        candidate = os.path.join(directory, f"{prefix}_{stamp}.{extension}")
        counter = 1
        while os.path.exists(candidate):
            candidate = os.path.join(directory, f"{prefix}_{stamp}_{counter}.{extension}")
            counter += 1
        return candidate

    def save_text(self, content, prefix="lottery_result", directory=None):
        path = self.build_timestamped_path(prefix, directory)
        return self.write_text(path, content)
