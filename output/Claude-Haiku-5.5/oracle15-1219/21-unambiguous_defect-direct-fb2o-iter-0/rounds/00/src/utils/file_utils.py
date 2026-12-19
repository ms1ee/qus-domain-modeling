"""File helper utilities: encoding-aware reading, output paths and timestamped names."""

import os
from datetime import datetime

DEFAULT_OUTPUT_DIR_NAME = "output"
READ_ENCODINGS = ("utf-8-sig", "gbk")


class FileUtils:
    """Common file operations used by the lottery system."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.path.join(os.getcwd(), DEFAULT_OUTPUT_DIR_NAME)

    @staticmethod
    def ensure_directory(path):
        if path and not os.path.isdir(path):
            os.makedirs(path, exist_ok=True)

    @staticmethod
    def generate_timestamped_filename(prefix, extension=".txt", when=None):
        when = when or datetime.now()
        return f"{prefix}_{when.strftime('%Y%m%d_%H%M%S')}{extension}"

    def build_output_path(self, prefix, extension=".txt"):
        return os.path.join(self.output_dir, self.generate_timestamped_filename(prefix, extension))

    def write_text(self, path, content):
        """Write text as UTF-8, creating parent directories. Returns the absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute))
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def read_text(self, path):
        """Read a text file trying several common encodings."""
        last_error = None
        for encoding in READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        if last_error is not None:
            raise last_error
        raise UnicodeDecodeError("unknown", b"", 0, 0, "unable to decode file")

    def read_lines(self, path):
        return self.read_text(path).splitlines()
