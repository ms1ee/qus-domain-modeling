"""File system helpers: reading employee files and writing timestamped reports."""

import datetime
import os


class FileUtils:
    """Utility class for file reading and writing."""

    DEFAULT_DIR_NAME = "output"

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.path.join(os.getcwd(), self.DEFAULT_DIR_NAME)

    def read_text(self, path):
        """Read a text file (UTF-8 with optional BOM, or GBK) and return its lines.

        Raises OSError if the file cannot be read, ValueError if the encoding is unsupported.
        """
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
            raise ValueError("文件编码不支持，请使用 UTF-8 或 GBK 编码")
        return text.splitlines()

    def write_text(self, path, content):
        """Write text content to path (creating directories) and return the absolute path."""
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def timestamped_path(self, prefix, extension=".txt", now=None):
        """Build a unique timestamped file path inside the output directory."""
        now = now or datetime.datetime.now()
        base = f"{prefix}_{now:%Y%m%d_%H%M%S}"
        path = os.path.join(self.output_dir, base + extension)
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.output_dir, f"{base}_{counter}{extension}")
            counter += 1
        return path

    def save_timestamped(self, prefix, content):
        """Save content to a timestamped TXT file and return its absolute path."""
        return self.write_text(self.timestamped_path(prefix), content)
