"""File access helpers: reading employee files and writing TXT outputs."""

import os
from datetime import datetime


class FileUtils:
    """Reads and writes text files used by the lottery system."""

    DEFAULT_OUTPUT_DIR = "output"
    ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_lines(self, path):
        """Read a text file and return its lines.

        Tries UTF-8 (with optional BOM) first and falls back to GBK,
        which is common for files exported from Chinese Windows systems.
        """
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise OSError(f"unable to decode file: {last_error}")

    def write_text(self, path, content):
        """Write text content (UTF-8) to the given path and return its absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_timestamped_path(self, prefix, directory=None, extension="txt"):
        """Build a unique output path such as output/lottery_results_20240101_120000.txt."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target_dir = directory or self.DEFAULT_OUTPUT_DIR
        return os.path.join(target_dir, f"{prefix}_{timestamp}.{extension}")

    def file_exists(self, path):
        """Return True if the given path is an existing regular file."""
        return os.path.isfile(path)
