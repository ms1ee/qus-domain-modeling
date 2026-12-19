"""File helper utilities: reading employee files and writing timestamped TXT reports."""

import datetime
import os
import time


class FileUtils:
    """Helper class for file input/output operations."""

    DEFAULT_OUTPUT_DIR = "output"

    def __init__(self, default_output_dir=None):
        self.default_output_dir = default_output_dir or self.DEFAULT_OUTPUT_DIR

    def read_lines(self, path):
        """Read a text file and return its lines. Tries UTF-8 first, then GBK."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        with open(path, "rb") as handle:
            raw = handle.read()
        text = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise OSError(f"无法识别文件编码：{path}")
        return text.splitlines()

    def ensure_directory(self, directory):
        """Create a directory if it does not exist."""
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path, content):
        """Write text content to a file using UTF-8 encoding."""
        parent = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(parent)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def build_timestamped_path(self, directory, prefix, extension=".txt", now=None):
        """
        Build a path such as lottery_report_2024-01-01_12-00-00.txt.
        If a file with that exact name already exists, wait until the next
        second so names never collide and the timestamp format stays strict.
        """
        now = now or datetime.datetime.now()
        while True:
            stamp = now.strftime("%Y-%m-%d_%H-%M-%S")
            path = os.path.join(directory, f"{prefix}_{stamp}{extension}")
            if not os.path.exists(path):
                return path
            time.sleep(0.2)
            now = datetime.datetime.now()

    def save_timestamped_text(self, content, directory=None, prefix="output"):
        """Save content to a timestamped TXT file and return its absolute path."""
        directory = directory or self.default_output_dir
        self.ensure_directory(directory)
        path = self.build_timestamped_path(directory, prefix, ".txt")
        self.write_text(path, content)
        return os.path.abspath(path)
