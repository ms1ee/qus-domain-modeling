"""File helpers: reading employee files and writing TXT outputs."""
import os
from datetime import datetime


class FileUtils:
    """Reads employee list files and writes timestamped TXT output files."""

    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir="output"):
        self.output_dir = output_dir

    def read_lines(self, path):
        """Return all lines of a text/CSV file, trying several encodings."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码。")

    def write_text(self, file_name, content):
        """Write content to output_dir/file_name and return the absolute path."""
        os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.join(self.output_dir, file_name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    @staticmethod
    def timestamped_file_name(prefix, extension="txt", when=None):
        """Build a file name such as lottery_report_20240101_120000.txt.

        The extension may be given with or without a leading dot.
        """
        when = when or datetime.now()
        extension = str(extension).lstrip(".")
        return f"{prefix}_{when:%Y%m%d_%H%M%S}.{extension}"

    @staticmethod
    def exists(path):
        """Return True if the given path exists."""
        return os.path.exists(path)
