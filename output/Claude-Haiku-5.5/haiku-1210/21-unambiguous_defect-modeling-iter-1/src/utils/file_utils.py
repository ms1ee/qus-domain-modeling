"""File helpers: reading input files, writing outputs, and building timestamped names."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading/writing helpers used across the system."""

    ENCODINGS = ("utf-8-sig", "gbk", "utf-8")
    DEFAULT_OUTPUT_DIR = "output"

    def __init__(self, base_dir=None):
        self.base_dir = base_dir or os.path.join(os.getcwd(), self.DEFAULT_OUTPUT_DIR)

    def read_text_lines(self, path):
        """Read a text file and return its lines, trying several common encodings."""
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在: {path}")
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text(self, path, content):
        """Write text content (UTF-8) to the given path, creating folders if needed."""
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_timestamped_name(self, prefix, extension="txt", when=None):
        """Build a file name such as lottery_report_20240101_120000.txt."""
        when = when or datetime.now()
        return f"{prefix}_{when.strftime('%Y%m%d_%H%M%S')}.{extension}"

    def build_output_path(self, prefix, extension="txt", when=None):
        """Build an absolute output path inside the output directory."""
        return os.path.join(self.base_dir, self.build_timestamped_name(prefix, extension, when))
