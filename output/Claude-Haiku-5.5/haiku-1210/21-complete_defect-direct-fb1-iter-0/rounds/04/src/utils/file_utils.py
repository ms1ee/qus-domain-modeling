"""File access helpers: reading employee files and writing text outputs."""

import os
from datetime import datetime


class FileUtils:
    """Helper for reading and writing files used by the lottery system."""

    DEFAULT_OUTPUT_DIR = "output"

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or self.DEFAULT_OUTPUT_DIR

    def read_lines(self, path):
        """Read a text file and return its lines.

        UTF-8 (with optional BOM) is tried first, then GBK for legacy
        Chinese-encoded files.
        """
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                return f.read().splitlines()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as f:
                return f.read().splitlines()

    def write_text(self, path, content):
        """Write text content to the given path (UTF-8) and return the path."""
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return path

    def build_timestamped_path(self, prefix, extension):
        """Build a unique timestamped file path inside the output directory."""
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.path.join(self.output_dir, f"{prefix}_{stamp}")
        path = f"{base}.{extension}"
        counter = 1
        while os.path.exists(path):
            path = f"{base}_{counter}.{extension}"
            counter += 1
        return path
