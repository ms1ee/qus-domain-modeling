"""File helpers: reading employee lists and saving TXT result files."""

import os
from datetime import datetime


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
        when = when or datetime.now()
        return "{}_{}.{}".format(prefix, when.strftime("%Y%m%d_%H%M%S"), extension)

    def save_timestamped_text(self, prefix, content, extension="txt"):
        """Save content to output_dir with a timestamped name; returns the file path."""
        self.ensure_directory(self.output_dir)
        base_name = self.build_timestamped_filename(prefix, extension)
        path = os.path.join(self.output_dir, base_name)
        counter = 1
        stem = base_name[: -(len(extension) + 1)]
        while os.path.exists(path):
            path = os.path.join(self.output_dir, "{}_{}.{}".format(stem, counter, extension))
            counter += 1
        return self.write_text(path, content)
