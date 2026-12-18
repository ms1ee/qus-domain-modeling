"""File helper utilities used across the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and output path helpers."""

    DEFAULT_OUTPUT_DIR = "output"
    ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or self.DEFAULT_OUTPUT_DIR

    def read_lines(self, path):
        """Read a text file, trying UTF-8 first and GBK as a fallback."""
        with open(path, "rb") as file:
            raw = file.read()
        text = None
        for encoding in self.ENCODINGS:
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise OSError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件。")
        return text.splitlines()

    def ensure_dir(self, directory):
        """Create a directory if it does not exist."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path, content):
        """Write text content to a file, creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_dir(directory)
        with open(path, "w", encoding="utf-8") as file:
            file.write(content)
        return path

    def make_output_path(self, prefix):
        """Create a unique timestamped TXT file path inside the output directory."""
        self.ensure_dir(self.output_dir)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        candidate = os.path.join(self.output_dir, f"{prefix}_{timestamp}.txt")
        counter = 1
        while os.path.exists(candidate):
            candidate = os.path.join(self.output_dir, f"{prefix}_{timestamp}_{counter}.txt")
            counter += 1
        return candidate
