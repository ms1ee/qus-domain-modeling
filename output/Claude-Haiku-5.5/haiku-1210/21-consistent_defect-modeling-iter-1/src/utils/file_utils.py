"""File helper functions: reading employee files and writing result files."""

import datetime
import os


class FileUtils:
    """Provides file reading, writing and result file naming."""

    RESULT_PREFIX = "LotteryResults_"
    RESULT_TIME_FORMAT = "%Y%m%d_%H%M%S"

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with optional BOM) first, then GBK.

        Raises OSError if the file cannot be opened and ValueError if decoding fails.
        """
        with open(path, "rb") as handle:
            raw = handle.read()
        for encoding in ("utf-8-sig", "gbk"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError(f"Unsupported text encoding: {path}")

    def write_text(self, path, content):
        """Write text content as UTF-8."""
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)

    def file_exists(self, path):
        return os.path.isfile(path)

    def generate_result_file_name(self, now=None):
        """Return the name LotteryResults_YYYYMMDD_HHMMSS.txt."""
        now = now or datetime.datetime.now()
        return f"{self.RESULT_PREFIX}{now.strftime(self.RESULT_TIME_FORMAT)}.txt"

    def build_result_path(self, directory, now=None):
        """Return the full path of a new result file inside the given directory."""
        return os.path.join(directory, self.generate_result_file_name(now))
