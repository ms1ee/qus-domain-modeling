"""File handling helpers."""

import os
from datetime import datetime


class FileUtils:
    """Provides simple file and path helpers used by the lottery system."""

    def ensure_directory(self, directory):
        """Create the directory (and parents) if it does not exist."""
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        return directory

    def join(self, directory, filename):
        """Join a directory and a file name."""
        return os.path.join(directory, filename) if directory else filename

    def write_text(self, path, content, encoding="utf-8"):
        """Write text to a file, creating parent directories if needed.

        Returns the absolute path of the written file.
        """
        parent = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(parent)
        with open(path, "w", encoding=encoding) as handle:
            handle.write(content)
        return os.path.abspath(path)

    def read_text(self, path, encoding="utf-8-sig"):
        """Read the whole text content of a file."""
        with open(path, "r", encoding=encoding) as handle:
            return handle.read()

    def timestamped_name(self, prefix, extension="txt", when=None):
        """Build a file name such as lottery_report_20240101_120000.txt."""
        when = when or datetime.now()
        ext = extension.lstrip(".")
        return f"{prefix}_{when.strftime('%Y%m%d_%H%M%S')}.{ext}"
