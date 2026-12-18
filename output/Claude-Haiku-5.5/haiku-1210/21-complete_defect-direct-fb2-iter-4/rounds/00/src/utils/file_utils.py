"""File reading and writing helpers used across the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for reading and writing text files."""

    DEFAULT_OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_lines(self, path):
        """Read a text file and return its lines.

        Raises FileNotFoundError if the file does not exist and ValueError
        if the file cannot be decoded with the supported encodings.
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
        raise ValueError(f"Unable to decode file: {path}") from last_error

    def write_text(self, path, content):
        """Write text content (UTF-8) to the given path and return its absolute path."""
        absolute_path = os.path.abspath(path)
        directory = os.path.dirname(absolute_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute_path

    def build_timestamped_path(self, prefix, directory=None, extension=".txt"):
        """Build a unique timestamped file path inside the output directory."""
        target_dir = directory if directory else self.DEFAULT_OUTPUT_DIR
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = f"{prefix}_{timestamp}"
        candidate = os.path.abspath(os.path.join(target_dir, base_name + extension))
        counter = 1
        while os.path.exists(candidate):
            candidate = os.path.abspath(
                os.path.join(target_dir, f"{base_name}_{counter}{extension}")
            )
            counter += 1
        return candidate

    def save_timestamped_text(self, prefix, content, directory=None):
        """Save content to a new timestamped TXT file and return its absolute path."""
        path = self.build_timestamped_path(prefix, directory=directory, extension=".txt")
        return self.write_text(path, content)
