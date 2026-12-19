"""File reading, writing and output path helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for reading employee files and writing reports."""

    OUTPUT_DIR = "."
    READ_ENCODINGS = ("utf-8-sig", "gbk")
    RESULT_PREFIX = "lottery_results"

    def read_lines(self, path):
        """Return the lines of a text/CSV file, trying several encodings."""
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("unsupported file encoding (use UTF-8 or GBK)")

    def write_text(self, path, content):
        """Write text to a file (UTF-8), creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(directory)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def ensure_directory(self, directory):
        if directory:
            os.makedirs(directory, exist_ok=True)

    def file_exists(self, path):
        return os.path.exists(path)

    def make_timestamped_name(self, prefix, extension=".txt", when=None):
        """Return '<prefix>_YYYYMMDD_HHMMSS<extension>'."""
        moment = when or datetime.now()
        return f"{prefix}_{moment.strftime('%Y%m%d_%H%M%S')}{extension}"

    def build_output_path(self, prefix=None, directory=None, extension=".txt"):
        """Build a timestamped path in the output directory.

        The name follows the pattern '<prefix>_YYYYMMDD_HHMMSS.txt'. The
        method never blocks: if a file with the same timestamp already exists
        it is overwritten by the caller, so the name stays in the strict format.
        """
        prefix = prefix or self.RESULT_PREFIX
        directory = directory or self.OUTPUT_DIR
        name = self.make_timestamped_name(prefix, extension)
        return os.path.join(directory, name)
