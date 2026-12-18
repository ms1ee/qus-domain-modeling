"""File I/O helpers used by the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Reads and writes text files and builds timestamped result file names."""

    ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def file_exists(self, path):
        """Return True if the given path is an existing regular file."""
        return os.path.isfile(path)

    def read_text(self, path):
        """Read a text file, trying several common encodings.

        Raises FileNotFoundError if the file does not exist and ValueError if
        the file cannot be decoded with any supported encoding.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"Unable to decode file: {path}") from last_error

    def write_text(self, path, content):
        """Write text content (UTF-8) to path, creating parent directories.

        Returns the absolute path of the written file.
        """
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_result_filename(self, when=None):
        """Return the file name 'LotteryResults_YYYYMMDD_HHMMSS.txt'."""
        when = when if when is not None else datetime.now()
        return f"LotteryResults_{when:%Y%m%d_%H%M%S}.txt"
