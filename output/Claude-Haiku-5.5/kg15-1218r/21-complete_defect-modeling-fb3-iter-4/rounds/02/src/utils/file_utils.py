"""File helper utilities: reading employee lists and writing TXT output files."""
import os
import time
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and output path helpers."""

    DEFAULT_OUTPUT_DIR = "output"
    ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir=None):
        self.output_dir = output_dir if output_dir else self.DEFAULT_OUTPUT_DIR

    def read_text_file(self, path):
        """Read a text file, trying UTF-8 (with BOM support) and then GBK."""
        with open(path, "rb") as handle:
            raw = handle.read()
        for encoding in self.ENCODINGS:
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码保存文件")

    def ensure_dir(self, directory):
        """Create a directory if it does not exist."""
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def write_text_file(self, path, content):
        """Write text content to a file (UTF-8) and return the path."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_dir(directory)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def build_output_path(self, prefix, extension="txt"):
        """Build a timestamped output path: {prefix}_YYYYMMDD_HHMMSS.{extension}.

        If a file with the same timestamp already exists, wait until the
        timestamp advances so the filename always keeps the specified format.
        """
        self.ensure_dir(self.output_dir)
        while True:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.output_dir, f"{prefix}_{stamp}.{extension}")
            if not os.path.exists(path):
                return path
            time.sleep(0.2)

    def file_exists(self, path):
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)
