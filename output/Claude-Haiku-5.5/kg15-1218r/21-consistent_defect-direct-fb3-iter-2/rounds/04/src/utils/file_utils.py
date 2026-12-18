"""File helpers: reading employee files and writing TXT reports."""

import datetime
import os


class FileUtils:
    """Provides file reading and writing helpers using only the standard library."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_lines(self, path):
        """Read a text file and return its lines without line terminators.

        Tries UTF-8 (with optional BOM) first, then GBK.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding, newline="") as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"Unable to decode file (supported: UTF-8, GBK): {last_error}")

    def write_text_file(self, path, content):
        """Write content to a UTF-8 text file, creating directories if needed.

        Returns the absolute path of the written file.
        """
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def generate_result_filename(self, now=None):
        """Return a file name in the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        now = now or datetime.datetime.now()
        return f"LotteryResults_{now.strftime('%Y%m%d_%H%M%S')}.txt"

    def save_text_report(self, content, directory=".", now=None):
        """Save report content under a timestamped file name and return its path."""
        path = os.path.join(directory, self.generate_result_filename(now))
        return self.write_text_file(path, content)
