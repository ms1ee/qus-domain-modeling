"""File reading, writing and report file naming utilities."""

import datetime
import os


class FileUtils:
    """Helpers for reading employee files and writing report files."""

    REPORT_PREFIX = "LotteryResults"

    def read_text_lines(self, path):
        """Read a text/CSV file and return its lines (BOM tolerant)."""
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read().splitlines()

    def write_text(self, path, content):
        """Write text content to a file (UTF-8). Returns the absolute path."""
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_report_filename(self, when=None):
        """Return the file name LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.datetime.now()
        return f"{self.REPORT_PREFIX}_{when:%Y%m%d_%H%M%S}.txt"

    def save_report(self, content, directory=None, when=None):
        """Save report content in the directory (default: current working directory).

        Returns the path of the saved file.
        """
        directory = directory or os.getcwd()
        path = os.path.join(directory, self.build_report_filename(when))
        return self.write_text(path, content)

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)
