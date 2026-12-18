"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Handles text file I/O for employee lists and reports."""

    DEFAULT_OUTPUT_DIR = "output"
    ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_file(self, path):
        """Read a text file, trying UTF-8 (with BOM) first and GBK as fallback."""
        with open(path, "rb") as handle:
            raw = handle.read()
        for encoding in self.ENCODINGS:
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码。")

    def write_text_file(self, path, content):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_timestamp_filename(self, prefix, extension="txt", when=None):
        when = when or datetime.now()
        return f"{prefix}_{when.strftime('%Y%m%d_%H%M%S')}.{extension}"

    def save_timestamped(self, prefix, content, directory=None):
        """Save content to a timestamped TXT file and return its absolute path."""
        directory = directory or self.DEFAULT_OUTPUT_DIR
        os.makedirs(directory, exist_ok=True)
        filename = self.build_timestamp_filename(prefix)
        path = os.path.join(directory, filename)
        counter = 1
        base, ext = os.path.splitext(path)
        while os.path.exists(path):
            path = f"{base}_{counter}{ext}"
            counter += 1
        return self.write_text_file(path, content)
