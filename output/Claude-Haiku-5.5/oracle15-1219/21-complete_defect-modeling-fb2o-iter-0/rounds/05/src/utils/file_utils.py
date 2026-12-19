"""File helpers: reading employee lists and writing TXT output files."""

import os
from datetime import datetime


class FileUtils:
    """Encapsulates file system operations used by the lottery system."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir="."):
        self.output_dir = output_dir

    def file_exists(self, path):
        return os.path.isfile(path)

    def read_text_lines(self, path):
        """Read a text/CSV file, trying UTF-8 first and GBK as a fallback."""
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码不受支持，请使用 UTF-8 或 GBK 编码")

    def ensure_dir(self, directory):
        if directory and directory != ".":
            os.makedirs(directory, exist_ok=True)

    def build_output_path(self, prefix, extension="txt"):
        """
        Build a timestamped output file name with the fixed format
        <prefix>_YYYYMMDD_HHMMSS.<ext>. The file is placed in the output
        directory (the current directory by default).
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        name = f"{prefix}_{timestamp}.{extension}"
        self.ensure_dir(self.output_dir)
        if self.output_dir in ("", "."):
            return name
        return os.path.join(self.output_dir, name)

    def write_text(self, path, content):
        """Write text content (UTF-8) and return the absolute path."""
        self.ensure_dir(os.path.dirname(os.path.abspath(path)))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)
