"""File helper utilities: reading employee lists and writing result files."""

import datetime
import os


class FileUtils:
    """Provides file reading, writing and result file naming helpers."""

    FILE_PREFIX = "LotteryResults"
    ENCODINGS = ("utf-8-sig", "gbk")

    @staticmethod
    def build_result_filename(when=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.datetime.now()
        return f"{FileUtils.FILE_PREFIX}_{when.strftime('%Y%m%d_%H%M%S')}.txt"

    def file_exists(self, path):
        """Return True when the given path is an existing regular file."""
        return bool(path) and os.path.isfile(path)

    def read_text_lines(self, path):
        """Read all lines of a text file, trying common encodings.

        Raises OSError when the file cannot be opened and ValueError when
        none of the supported encodings can decode it.
        """
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise ValueError(f"unsupported file encoding: {last_error}")

    def write_text(self, path, content):
        """Write text content as UTF-8 and return the absolute file path."""
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute
