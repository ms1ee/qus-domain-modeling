"""File helper utilities used by the lottery system."""

import datetime
import os


class FileUtils:
    """Provides reading and writing helpers for text files."""

    READ_ENCODINGS = ("utf-8-sig", "gb18030")

    def __init__(self, output_dir="output"):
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

    def build_timestamped_path(self, prefix, extension=".txt"):
        """Build a unique absolute file path inside the output directory."""
        os.makedirs(self.output_dir, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = f"{prefix}_{timestamp}"
        path = os.path.abspath(os.path.join(self.output_dir, base_name + extension))
        counter = 1
        while os.path.exists(path):
            path = os.path.abspath(
                os.path.join(self.output_dir, f"{base_name}_{counter}{extension}")
            )
            counter += 1
        return path
