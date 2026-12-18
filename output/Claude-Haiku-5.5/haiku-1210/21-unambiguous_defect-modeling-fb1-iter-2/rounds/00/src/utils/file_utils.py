"""File helper utilities."""

import os
from datetime import datetime


class FileUtils:
    """Read/write helpers and timestamped file naming."""

    ENCODING = "utf-8"

    def ensure_directory(self, directory):
        if directory:
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path, content):
        """Write text to path (creating directories as needed). Returns absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute))
        with open(absolute, "w", encoding=self.ENCODING) as handle:
            handle.write(content)
        return absolute

    def read_text(self, path):
        with open(path, "r", encoding=self.ENCODING) as handle:
            return handle.read()

    def file_exists(self, path):
        return os.path.isfile(path)

    def build_timestamped_name(self, prefix, extension="txt", when=None):
        moment = when or datetime.now()
        return f"{prefix}_{moment.strftime('%Y%m%d_%H%M%S')}.{extension}"

    def unique_path(self, directory, file_name):
        """Return a path inside directory that does not overwrite an existing file."""
        base, ext = os.path.splitext(file_name)
        candidate = os.path.join(directory, file_name)
        counter = 1
        while os.path.exists(candidate):
            candidate = os.path.join(directory, f"{base}_{counter}{ext}")
            counter += 1
        return candidate
