"""File reading and saving helpers."""

import datetime
import os


class FileUtils:
    """Utilities for reading input files and saving timestamped text output."""

    DEFAULT_OUTPUT_DIR = "output"

    def read_lines(self, path):
        """Read all lines of a text/CSV file. Tries UTF-8 first, then GBK.

        Raises FileNotFoundError if the file does not exist and OSError if the
        content cannot be decoded.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise OSError("unsupported file encoding")

    def ensure_directory(self, directory):
        """Create the directory if it does not already exist."""
        os.makedirs(directory, exist_ok=True)

    def build_timestamped_name(self, prefix, extension=".txt", now=None):
        """Build a file name like lottery_report_20240101_120000.txt."""
        moment = now or datetime.datetime.now()
        return f"{prefix}_{moment.strftime('%Y%m%d_%H%M%S')}{extension}"

    def save_text(self, content, prefix="lottery_report", directory=None):
        """Save text content to a timestamped file and return its absolute path."""
        target_dir = directory or os.path.join(os.getcwd(), self.DEFAULT_OUTPUT_DIR)
        self.ensure_directory(target_dir)
        file_name = self.build_timestamped_name(prefix)
        path = os.path.join(target_dir, file_name)
        counter = 1
        base, ext = os.path.splitext(path)
        while os.path.exists(path):
            path = f"{base}_{counter}{ext}"
            counter += 1
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)
