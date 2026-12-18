"""File access helpers for reading employee lists and writing reports."""

import os
from datetime import datetime


class FileUtils:
    """Reads and writes text files used by the lottery system."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_lines(self, path):
        """Return the lines of a text/CSV file.

        Raises FileNotFoundError if the path is not a file, and ValueError if
        the file cannot be decoded with any supported encoding.
        """
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(path)
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"unsupported file encoding ({last_error})")

    def write_text(self, path, content):
        """Write text content to path (UTF-8), creating directories if needed.

        Returns the absolute path of the written file.
        """
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def make_timestamp_filename(self, now=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        now = now or datetime.now()
        return f"LotteryResults_{now.strftime('%Y%m%d_%H%M%S')}.txt"

    def default_output_path(self, directory=None):
        """Return a timestamped output path inside the directory (default: cwd)."""
        return os.path.join(directory or os.getcwd(), self.make_timestamp_filename())
