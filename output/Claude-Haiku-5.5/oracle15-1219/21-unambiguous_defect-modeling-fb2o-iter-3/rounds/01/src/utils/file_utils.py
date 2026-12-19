"""File access helpers: reading employee files and writing TXT results."""

import os
from datetime import datetime


class FileUtils:
    """Reads text files with several common encodings and writes TXT output."""

    ENCODINGS = ("utf-8-sig", "gb18030", "utf-8")

    def read_lines(self, path):
        """Return the lines of a text file, trying several encodings."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在: {path}")
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件")

    def write_text(self, file_name, content):
        """Write content as UTF-8 text and return the absolute file path."""
        absolute_path = os.path.abspath(file_name)
        directory = os.path.dirname(absolute_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute_path

    def build_timestamped_name(self, prefix, extension="txt", when=None):
        """Build a file name such as lottery_report_20240101_120000.txt."""
        moment = when or datetime.now()
        return f"{prefix}_{moment:%Y%m%d_%H%M%S}.{extension}"
