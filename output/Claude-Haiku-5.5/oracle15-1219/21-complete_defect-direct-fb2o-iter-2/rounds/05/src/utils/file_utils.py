"""File handling helpers used across the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and path helper methods."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def file_exists(self, path: str) -> bool:
        """Return True if the given path points to an existing file."""
        return os.path.isfile(path)

    def read_lines(self, path: str) -> list:
        """Read a text file and return its lines without line terminators.

        UTF-8 (with optional BOM) is tried first, then GBK.
        Raises UnicodeDecodeError if neither encoding works.
        """
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error

    def ensure_directory(self, directory: str) -> None:
        """Create the directory (and parents) if it does not exist."""
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path: str, content: str) -> str:
        """Write text content to a file (UTF-8) and return its absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute))
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_timestamp_path(self, directory: str, prefix: str, extension: str = ".txt") -> str:
        """Build a unique file path <directory>/<prefix>_YYYYmmdd_HHMMSS<extension>.

        If a file with that name already exists (e.g. saved in the same second),
        a numeric suffix _1, _2, ... is appended before the extension.
        """
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        candidate = os.path.join(directory, f"{prefix}_{stamp}{extension}")
        counter = 1
        while os.path.exists(candidate):
            candidate = os.path.join(directory, f"{prefix}_{stamp}_{counter}{extension}")
            counter += 1
        return candidate
