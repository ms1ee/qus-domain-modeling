"""File and path helpers."""
import os
from datetime import datetime


class FileUtils:
    """Reads, writes and names output files."""

    DEFAULT_OUTPUT_DIR = "output"

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.path.join(os.getcwd(), self.DEFAULT_OUTPUT_DIR)

    def read_text(self, path):
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read()

    def write_text(self, path, content):
        """Write UTF-8 text, creating parent directories. Returns the absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def file_exists(self, path):
        return os.path.exists(path)

    @staticmethod
    def build_timestamped_name(prefix, ext="txt", when=None):
        when = when or datetime.now()
        return f"{prefix}_{when:%Y%m%d_%H%M%S}.{ext}"

    def save_with_timestamp(self, prefix, content):
        """Save content to output_dir with a timestamped name. Returns the saved path."""
        os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.join(self.output_dir, self.build_timestamped_name(prefix))
        base, ext = os.path.splitext(path)
        counter = 1
        while os.path.exists(path):
            path = f"{base}_{counter}{ext}"
            counter += 1
        return self.write_text(path, content)
