"""File access helpers: reading employee lists and writing TXT reports."""

import os
from datetime import datetime


class FileUtils:
    """Utility class for reading and writing files used by the lottery system."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.path.join(os.getcwd(), "output")

    def read_lines(self, path):
        """Read all lines from a text/CSV file.

        Tries UTF-8 (with optional BOM, as produced by Excel) first and falls
        back to GBK for files saved by older Chinese Windows tools.
        """
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text(self, path, content):
        """Write text content to a file (UTF-8). Returns the absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def make_timestamped_path(self, prefix, extension=".txt"):
        """Build a path inside the output directory with a timestamp suffix."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{prefix}_{timestamp}{extension}")

    def file_exists(self, path):
        """Return True if the given path is an existing regular file."""
        return os.path.isfile(path)
