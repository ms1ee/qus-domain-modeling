"""File helpers: timestamped TXT output and text reading."""

import datetime
import os


class FileUtils:
    """Handles reading and writing text files used by the lottery system."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.getcwd()

    def ensure_directory(self, directory):
        os.makedirs(directory, exist_ok=True)
        return directory

    def build_timestamped_name(self, prefix, now=None):
        """Return '<prefix>_YYYY-mm-dd_HH-MM-SS.txt' (no colons, safe on all platforms)."""
        moment = now or datetime.datetime.now()
        return f"{prefix}_{moment:%Y-%m-%d_%H-%M-%S}.txt"

    def write_text(self, path, content):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def write_timestamped_file(self, prefix, content):
        """Write content to <output_dir>/<prefix>_<YYYY-mm-dd_HH-MM-SS>.txt and return the absolute path."""
        self.ensure_directory(self.output_dir)
        path = os.path.join(self.output_dir, self.build_timestamped_name(prefix))
        return self.write_text(path, content)

    def read_text(self, path):
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError:
                continue
        raise ValueError(f"Unable to decode file: {path}")
