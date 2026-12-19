"""File handling helpers for reading employee lists and writing reports."""

import datetime
import os


class FileUtils:
    """Thin wrapper around common file operations."""

    def read_lines(self, path: str, encoding: str = "utf-8-sig") -> list:
        """Read a text file and return its lines (BOM-tolerant)."""
        with open(path, "r", encoding=encoding) as handle:
            return handle.read().splitlines()

    def ensure_dir(self, directory: str) -> None:
        """Create a directory (and parents) if it does not exist."""
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path: str, content: str, encoding: str = "utf-8") -> str:
        """Write text content to a file, creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_dir(directory)
        with open(path, "w", encoding=encoding) as handle:
            handle.write(content)
        return os.path.abspath(path)

    def file_exists(self, path: str) -> bool:
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)

    def timestamped_filename(self, now=None, prefix: str = "LotteryResults", ext: str = ".txt") -> str:
        """Build a file name such as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        if now is None:
            now = datetime.datetime.now()
        return f"{prefix}_{now.strftime('%Y%m%d_%H%M%S')}{ext}"

    def build_output_path(self, directory: str, filename: str) -> str:
        """Join a directory and file name into an absolute path."""
        return os.path.abspath(os.path.join(directory, filename))
