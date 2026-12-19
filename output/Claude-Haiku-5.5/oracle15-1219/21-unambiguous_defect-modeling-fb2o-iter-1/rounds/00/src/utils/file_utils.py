"""File helpers: reading employee lists, writing timestamped TXT reports."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and path generation helpers."""

    DEFAULT_OUTPUT_DIR_NAME = "output"
    TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"

    def __init__(self, output_dir=None):
        if output_dir is None:
            output_dir = os.path.join(os.getcwd(), self.DEFAULT_OUTPUT_DIR_NAME)
        self.output_dir = output_dir

    def file_exists(self, path):
        """Return True if the given path refers to an existing file."""
        return bool(path) and os.path.isfile(path)

    def read_lines(self, path):
        """Read a text file, trying UTF-8 (with BOM support) first, then GBK."""
        last_error = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise last_error

    def ensure_directory(self, directory):
        """Create a directory (including parents) if it does not exist."""
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def build_timestamped_path(self, prefix, extension="txt", now=None):
        """Build a unique timestamped file path inside the output directory."""
        if now is None:
            now = datetime.now()
        self.ensure_directory(self.output_dir)
        base_name = f"{prefix}_{now.strftime(self.TIMESTAMP_FORMAT)}"
        path = os.path.join(self.output_dir, f"{base_name}.{extension}")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.output_dir, f"{base_name}_{counter}.{extension}")
            counter += 1
        return path

    def write_text(self, path, content):
        """Write text content to a file using UTF-8 with BOM (readable by Windows editors)."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(directory)
        with open(path, "w", encoding="utf-8-sig", newline="\n") as handle:
            handle.write(content)
        return path
