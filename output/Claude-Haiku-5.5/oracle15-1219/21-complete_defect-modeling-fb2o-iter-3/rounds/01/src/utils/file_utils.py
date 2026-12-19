"""File helper functions used by the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Reads and writes text files and generates timestamped file paths."""

    READ_ENCODING = "utf-8-sig"  # tolerates a BOM written by spreadsheet tools
    WRITE_ENCODING = "utf-8"

    def read_text(self, path: str) -> str:
        """Return the full text content of the file at ``path``."""
        with open(path, "r", encoding=self.READ_ENCODING) as handle:
            return handle.read()

    def write_text(self, path: str, content: str) -> str:
        """Write ``content`` to ``path``, creating parent directories if needed.

        Returns the absolute path of the written file.
        """
        absolute_path = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute_path))
        with open(absolute_path, "w", encoding=self.WRITE_ENCODING) as handle:
            handle.write(content)
        return absolute_path

    def ensure_directory(self, directory: str) -> None:
        """Create ``directory`` (and parents) if it does not exist."""
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def file_exists(self, path: str) -> bool:
        """Return True if ``path`` refers to an existing regular file."""
        return os.path.isfile(path)

    def generate_timestamped_path(self, directory: str, prefix: str,
                                  extension: str = ".txt") -> str:
        """Build ``<directory>/<prefix>_YYYYMMDD_HHMMSS<extension>``.

        If that file already exists, a numeric suffix ``_1``, ``_2``, ...
        is appended so that earlier reports are never overwritten.
        """
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        candidate = os.path.join(directory, f"{prefix}_{stamp}{extension}")
        counter = 1
        while os.path.exists(candidate):
            candidate = os.path.join(directory, f"{prefix}_{stamp}_{counter}{extension}")
            counter += 1
        return candidate
