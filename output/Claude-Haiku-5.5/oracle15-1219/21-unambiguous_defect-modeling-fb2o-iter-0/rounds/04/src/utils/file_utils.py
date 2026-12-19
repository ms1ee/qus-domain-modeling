"""File helpers: reading employee lists and saving TXT result files."""

import os
from datetime import datetime, timedelta


class FileUtils:
    """Provides text file reading/writing and timestamped file naming."""

    DEFAULT_OUTPUT_DIR_NAME = "output"

    def __init__(self, output_dir=None):
        if output_dir is None:
            output_dir = os.path.join(os.getcwd(), self.DEFAULT_OUTPUT_DIR_NAME)
        self.output_dir = output_dir

    def ensure_directory(self, directory):
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with optional BOM) first, then GBK."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as handle:
                return handle.read()

    def write_text(self, path, content):
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(directory)
        with open(path, "w", encoding="utf-8-sig", newline="\n") as handle:
            handle.write(content)
        return path

    def build_timestamped_filename(self, prefix, extension="txt", when=None):
        """Name format: <prefix>_YYYYMMDD_HHMMSS.<extension>"""
        when = when or datetime.now()
        return "{}_{}.{}".format(prefix, when.strftime("%Y%m%d_%H%M%S"), extension)

    def save_timestamped_text(self, prefix, content, extension="txt"):
        """Save content to output_dir with a timestamped name; returns the file path.

        If a file with the same timestamp already exists, the timestamp is advanced
        by one second so the name keeps the strict timestamp format and nothing is overwritten.
        """
        self.ensure_directory(self.output_dir)
        when = datetime.now()
        path = os.path.join(self.output_dir, self.build_timestamped_filename(prefix, extension, when))
        while os.path.exists(path):
            when = when + timedelta(seconds=1)
            path = os.path.join(self.output_dir, self.build_timestamped_filename(prefix, extension, when))
        return self.write_text(path, content)
