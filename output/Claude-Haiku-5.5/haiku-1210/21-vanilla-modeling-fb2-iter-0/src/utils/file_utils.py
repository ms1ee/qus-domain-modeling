"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helper functions for reading the employee list and saving reports."""

    REPORT_PREFIX = "LotteryResults"

    def read_lines(self, path):
        """Read a text/CSV file and return its lines without line terminators."""
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read().splitlines()

    def file_exists(self, path):
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)

    def build_report_filename(self, when=None):
        """Return a file name in the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{self.REPORT_PREFIX}_{when.strftime('%Y%m%d_%H%M%S')}.txt"

    def write_text(self, path, content):
        """Write text content to the given path (UTF-8) and return the absolute path."""
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def save_report(self, content, directory=None, when=None):
        """Save report content under a timestamped file name and return its path."""
        directory = directory or os.getcwd()
        path = os.path.join(directory, self.build_report_filename(when))
        return self.write_text(path, content)
