"""File helper functions."""

import os
from datetime import datetime


class FileUtils:
    """Reads and writes text files used by the lottery system."""

    READ_ENCODINGS = ("utf-8-sig", "gbk")
    WRITE_ENCODING = "utf-8"

    def read_lines(self, path):
        """Read a text file, trying UTF-8 (with BOM) and then GBK."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as error:
                last_error = error
        raise ValueError(f"Unable to decode file: {path}") from last_error

    def write_text(self, path, content):
        """Write text content to a file, creating directories as needed.

        Returns the absolute path of the written file.
        """
        absolute = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute))
        with open(absolute, "w", encoding=self.WRITE_ENCODING) as handle:
            handle.write(content)
        return absolute

    def ensure_directory(self, directory):
        if directory:
            os.makedirs(directory, exist_ok=True)

    def file_exists(self, path):
        return os.path.isfile(path)

    def build_timestamped_path(self, directory, prefix, extension):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(directory, f"{prefix}_{stamp}.{extension}")
