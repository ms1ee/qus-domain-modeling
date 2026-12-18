"""File helper utilities: reading employee files and writing timestamped outputs."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading and writing helpers using only the standard library."""

    DEFAULT_OUTPUT_DIR = "output"
    TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"

    def __init__(self):
        pass

    def read_text(self, path):
        """Read a text file. Tries UTF-8 (with optional BOM) first, then GBK."""
        with open(path, "rb") as handle:
            raw = handle.read()
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return raw.decode("gbk")

    def ensure_directory(self, directory):
        """Create the directory if it does not already exist."""
        os.makedirs(directory, exist_ok=True)

    def build_timestamped_filename(self, prefix, extension, when=None):
        """Build a file name such as lottery_report_20240101_120000.txt."""
        moment = when if when is not None else datetime.now()
        timestamp = moment.strftime(self.TIMESTAMP_FORMAT)
        return f"{prefix}_{timestamp}.{extension}"

    def write_text(self, directory, filename, content):
        """Write text content into directory/filename. Returns the absolute path.

        If the file already exists, a numeric suffix is appended to avoid overwriting.
        """
        self.ensure_directory(directory)
        base, ext = os.path.splitext(filename)
        path = os.path.join(directory, filename)
        counter = 1
        while os.path.exists(path):
            path = os.path.join(directory, f"{base}_{counter}{ext}")
            counter += 1
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        return os.path.abspath(path)
