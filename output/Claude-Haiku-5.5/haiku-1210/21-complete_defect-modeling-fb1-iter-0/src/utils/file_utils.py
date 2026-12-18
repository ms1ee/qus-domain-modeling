"""File helper utilities used for reading employee lists and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and path helper operations."""

    DEFAULT_OUTPUT_DIR = "output"
    ENCODINGS_TO_TRY = ("utf-8-sig", "gbk")

    def __init__(self):
        pass

    def file_exists(self, path):
        """Return True if the given path points to an existing regular file."""
        return os.path.isfile(path)

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with BOM support) first and GBK as a fallback.

        Raises ValueError if the file cannot be decoded with any supported encoding.
        """
        with open(path, "rb") as handle:
            raw = handle.read()
        for encoding in self.ENCODINGS_TO_TRY:
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("unsupported file encoding (please save the file as UTF-8 or GBK)")

    def ensure_directory(self, directory):
        """Create the directory (and parents) if it does not exist."""
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path, content):
        """Write text content to a file using UTF-8, creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(directory)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def build_output_path(self, prefix, directory=None, extension="txt"):
        """Build a timestamped output file path, e.g. output/lottery_report_20240101_120000.txt."""
        target_dir = directory or self.DEFAULT_OUTPUT_DIR
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(target_dir, f"{prefix}_{stamp}.{extension}")
