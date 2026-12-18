"""File reading and writing helpers used across the lottery system."""

import os
import time
from datetime import datetime


class FileUtils:
    """Helpers for reading and writing text files."""

    DEFAULT_OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")
    RESULT_FILE_PREFIX = "lottery_results"
    MAX_WAIT_ATTEMPTS = 5
    WAIT_INTERVAL_SECONDS = 0.2

    def read_lines(self, path):
        """Read a text file and return its lines.

        Raises FileNotFoundError if the file does not exist and ValueError
        if the file cannot be decoded with the supported encodings.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")

        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"Unable to decode file: {path}") from last_error

    def write_text(self, path, content):
        """Write text content (UTF-8) to the given path and return its absolute path."""
        absolute_path = os.path.abspath(path)
        directory = os.path.dirname(absolute_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute_path

    def build_timestamped_path(self, prefix, directory=None, extension=".txt"):
        """Build a timestamped file path named <prefix>_YYYYMMDD_HHMMSS<extension>.

        If a file with that name already exists, wait briefly for the next second
        so the name keeps the required format. After a bounded number of attempts
        the existing path is reused (overwritten) rather than blocking indefinitely.
        """
        target_dir = directory if directory else self.DEFAULT_OUTPUT_DIR
        candidate = None
        for _ in range(self.MAX_WAIT_ATTEMPTS):
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            candidate = os.path.abspath(
                os.path.join(target_dir, f"{prefix}_{timestamp}{extension}")
            )
            if not os.path.exists(candidate):
                return candidate
            time.sleep(self.WAIT_INTERVAL_SECONDS)
        return candidate

    def save_timestamped_text(self, prefix, content, directory=None):
        """Save content to a new timestamped TXT file and return its absolute path."""
        path = self.build_timestamped_path(prefix, directory=directory, extension=".txt")
        return self.write_text(path, content)
