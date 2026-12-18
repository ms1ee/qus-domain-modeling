"""File helper utilities."""
import os
from datetime import datetime


class FileUtils:
    """Simple file operations used by the lottery system."""

    def read_text(self, path, encoding="utf-8"):
        with open(path, "r", encoding=encoding) as handle:
            return handle.read()

    def write_text(self, path, content, encoding="utf-8"):
        """Write text to path (creating directories if needed). Returns absolute path."""
        abs_path = os.path.abspath(path)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, "w", encoding=encoding) as handle:
            handle.write(content)
        return abs_path

    def file_exists(self, path):
        return os.path.isfile(path)

    def build_timestamped_path(self, prefix, extension="txt", directory=".", now=None):
        """Build a path such as <directory>/<prefix>_YYYYmmdd_HHMMSS.<extension>.

        If that file already exists, a numeric suffix (_1, _2, ...) is appended
        so that earlier files are never overwritten.
        """
        current = now if now is not None else datetime.now()
        base = f"{prefix}_{current.strftime('%Y%m%d_%H%M%S')}"
        path = os.path.join(directory, f"{base}.{extension}")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(directory, f"{base}_{counter}.{extension}")
            counter += 1
        return path
