"""File system helpers: output directory, timestamped names and text writing."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for writing TXT output files."""

    DEFAULT_OUTPUT_DIR_NAME = "lottery_output"

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.path.join(os.getcwd(), self.DEFAULT_OUTPUT_DIR_NAME)

    def ensure_directory(self, directory):
        os.makedirs(directory, exist_ok=True)
        return directory

    def timestamped_filename(self, prefix, extension, when=None):
        """e.g. lottery_result_20240131_153045.txt"""
        when = when or datetime.now()
        ext = extension.lstrip(".")
        return f"{prefix}_{when:%Y%m%d_%H%M%S}.{ext}"

    def write_text(self, path, content, encoding="utf-8"):
        """Write text to path (creating parent directories). Returns absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute))
        with open(absolute, "w", encoding=encoding) as handle:
            handle.write(content)
        return absolute

    def save_text_report(self, prefix, extension, content):
        """Save content into output_dir with a timestamped name. Returns the path."""
        self.ensure_directory(self.output_dir)
        filename = self.timestamped_filename(prefix, extension)
        path = os.path.join(self.output_dir, filename)
        counter = 1
        base, ext = os.path.splitext(path)
        while os.path.exists(path):
            path = f"{base}_{counter}{ext}"
            counter += 1
        return self.write_text(path, content)

    def read_text(self, path, encoding="utf-8"):
        with open(path, "r", encoding=encoding) as handle:
            return handle.read()

    def file_exists(self, path):
        return os.path.isfile(path)
