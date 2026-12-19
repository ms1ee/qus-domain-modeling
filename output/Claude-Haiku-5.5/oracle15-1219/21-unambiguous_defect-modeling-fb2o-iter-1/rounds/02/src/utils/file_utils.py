"""File helpers: reading employee lists, writing timestamped TXT reports."""

import os
import time
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and path generation helpers."""

    DEFAULT_OUTPUT_DIR_NAME = "output"
    TIMESTAMP_FORMAT = "%Y-%m-%d_%H-%M-%S"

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
        """Build a timestamped file path in the output directory.

        Format: <prefix>_YYYY-MM-DD_HH-MM-SS.<extension>. If a file with that exact
        name already exists, wait until the clock moves to the next second so the
        name keeps the standard timestamp format instead of getting a suffix.
        """
        self.ensure_directory(self.output_dir)
        current = now if now is not None else datetime.now()
        while True:
            name = f"{prefix}_{current.strftime(self.TIMESTAMP_FORMAT)}.{extension}"
            path = os.path.join(self.output_dir, name)
            if not os.path.exists(path):
                return path
            if now is not None:
                # Explicit time given and it is taken: cannot advance the clock.
                raise FileExistsError(f"File already exists: {path}")
            time.sleep(0.2)
            current = datetime.now()

    def write_text(self, path, content):
        """Write text content to a file using UTF-8 with BOM (readable by Windows editors)."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(directory)
        with open(path, "w", encoding="utf-8-sig", newline="\n") as handle:
            handle.write(content)
        return path
