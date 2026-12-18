"""File helper utilities: reading employee lists and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading and writing helpers."""

    READ_ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_text_lines(self, path):
        """Read a text/CSV file and return its lines.

        Raises FileNotFoundError if the file does not exist and ValueError
        if the encoding cannot be determined.
        """
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text(self, path, content):
        """Write text content to a UTF-8 file and return its absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_result_filename(self, when=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"LotteryResults_{when:%Y%m%d_%H%M%S}.txt"

    def generate_result_path(self, directory=".", when=None):
        """Return the full path for a new result file inside the directory."""
        return os.path.join(directory, self.build_result_filename(when))
