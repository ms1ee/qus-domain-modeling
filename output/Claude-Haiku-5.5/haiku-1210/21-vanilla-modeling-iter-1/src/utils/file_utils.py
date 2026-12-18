"""File helper utilities: reading, writing and naming result files."""

import os
from datetime import datetime


class FileUtils:
    """Provides helpers for reading source lists and writing TXT results."""

    # Encodings tried in order when reading employee list files.
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    RESULT_PREFIX = "LotteryResults"

    def read_text_file(self, path):
        """Read a text file and return its content.

        Raises FileNotFoundError if the file does not exist and ValueError
        if none of the supported encodings can decode the file.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(path)

        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise ValueError(f"unsupported encoding ({last_error})")

    def write_text_file(self, path, content):
        """Write text content to the given path using UTF-8 encoding."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def build_result_filename(self, when=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{self.RESULT_PREFIX}_{when.strftime('%Y%m%d_%H%M%S')}.txt"

    def build_result_path(self, directory=None, when=None):
        """Return the full path for a new result file in the given directory."""
        directory = directory or os.getcwd()
        return os.path.join(directory, self.build_result_filename(when))
