"""File system helpers: reading, writing and timestamped file names."""

import datetime
import os


class FileUtils:
    """Provides file operations used by the lottery system."""

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.path.join(os.getcwd(), "output")

    def ensure_dir(self, path):
        """Create a directory (including parents) if it does not exist."""
        os.makedirs(path, exist_ok=True)
        return path

    def read_text(self, path, encoding="utf-8"):
        """Read a text file and return its content."""
        with open(path, "r", encoding=encoding) as handle:
            return handle.read()

    def write_text(self, path, content, encoding="utf-8"):
        """Write text to a file, creating parent directories. Returns the absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_dir(os.path.dirname(absolute))
        with open(absolute, "w", encoding=encoding) as handle:
            handle.write(content)
        return absolute

    def build_timestamped_name(self, prefix, extension="txt", when=None):
        """Build a file name such as lottery_report_20240101_120000.txt."""
        when = when or datetime.datetime.now()
        return f"{prefix}_{when:%Y%m%d_%H%M%S}.{extension}"

    def build_output_path(self, prefix, extension="txt"):
        """Return a unique timestamped path inside the output directory."""
        self.ensure_dir(self.output_dir)
        base_name = self.build_timestamped_name(prefix, extension)
        path = os.path.join(self.output_dir, base_name)
        counter = 1
        stem, ext = os.path.splitext(base_name)
        while os.path.exists(path):
            path = os.path.join(self.output_dir, f"{stem}_{counter}{ext}")
            counter += 1
        return path
