"""File helpers: reading the employee list and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Provides file read/write helpers."""

    def read_text_file(self, path):
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            return handle.read()

    def write_text_file(self, file_name, content):
        """Writes content to file_name in the current working directory.

        Returns the absolute path of the written file.
        """
        path = os.path.abspath(file_name)
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def generate_result_filename(self, when=None):
        when = when or datetime.now()
        return when.strftime("LotteryResults_%Y%m%d_%H%M%S.txt")
