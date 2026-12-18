"""File helper utilities used by the lottery system."""

import datetime
import os


class FileUtils:
    """Provides reading and writing helpers for text files."""

    READ_ENCODINGS = ("utf-8-sig", "gb18030")
    TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"
    RESULT_FILE_PREFIX = "lottery_results"

    def __init__(self, output_dir="."):
        self.output_dir = output_dir

    def read_text_lines(self, path):
        """Read a text file and return its lines.

        Tries UTF-8 (with optional BOM) first, then GB18030 for files saved
        by common Chinese Windows editors.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")

        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"Unable to decode file: {path} ({last_error})")

    def write_text(self, path, content):
        """Write text content to a file using UTF-8 encoding."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_timestamped_path(self, prefix=None, extension=".txt"):
        """Build a unique absolute path named <prefix>_YYYYMMDD_HHMMSS<extension>.

        The file is placed in output_dir (the current working directory by default).
        If a file with that name already exists, the timestamp is advanced by
        one second until the name is free, so the format is always preserved.
        """
        if prefix is None:
            prefix = self.RESULT_FILE_PREFIX
        os.makedirs(self.output_dir, exist_ok=True)
        moment = datetime.datetime.now()
        while True:
            name = f"{prefix}_{moment.strftime(self.TIMESTAMP_FORMAT)}{extension}"
            path = os.path.abspath(os.path.join(self.output_dir, name))
            if not os.path.exists(path):
                return path
            moment += datetime.timedelta(seconds=1)
