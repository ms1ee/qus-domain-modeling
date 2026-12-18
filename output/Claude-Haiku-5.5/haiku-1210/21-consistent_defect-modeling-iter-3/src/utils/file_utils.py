"""File helpers: reading employee files and saving TXT result files."""

import os
from datetime import datetime


class FileUtils:
    """Reads text files and writes timestamped result files."""

    READ_ENCODINGS = ("utf-8-sig", "gbk")
    RESULT_PREFIX = "LotteryResults"

    def read_text_lines(self, path):
        """Return the lines of a text file, trying several common encodings.

        Raises OSError if the file cannot be opened and ValueError if the
        content cannot be decoded with any supported encoding.
        """
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"Unable to decode file: {path}") from last_error

    def generate_result_file_name(self, when=None):
        """Return a name in the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{self.RESULT_PREFIX}_{when:%Y%m%d_%H%M%S}.txt"

    def write_text_file(self, path, content):
        """Write text content (UTF-8) to the given path and return its absolute path."""
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def save_results_file(self, content, directory="."):
        """Save content as a timestamped TXT file inside directory and return its path."""
        path = os.path.join(directory, self.generate_result_file_name())
        return self.write_text_file(path, content)
