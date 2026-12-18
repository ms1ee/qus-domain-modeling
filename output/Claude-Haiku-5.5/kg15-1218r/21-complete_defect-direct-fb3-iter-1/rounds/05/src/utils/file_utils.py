"""File reading and writing helpers."""

import datetime
import os


class FileUtils:
    """Handles reading employee files and writing TXT output files."""

    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir="."):
        self.output_dir = output_dir

    def read_lines(self, path):
        """Return all lines of a text file.

        Raises FileNotFoundError if the file does not exist and ValueError if
        the file cannot be decoded with any supported encoding.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"unsupported file encoding ({last_error})")

    def write_text(self, filename, content):
        """Write content to output_dir/filename and return the absolute path."""
        if self.output_dir:
            os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.join(self.output_dir or ".", filename)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    @staticmethod
    def timestamped_filename(prefix, extension=".txt"):
        """Build a file name such as lottery_results_20240101_120000.txt."""
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{prefix}_{stamp}{extension}"

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)
