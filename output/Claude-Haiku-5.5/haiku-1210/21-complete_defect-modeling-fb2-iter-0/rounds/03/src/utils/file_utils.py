"""File helper utilities used for saving reports and reading files."""

import datetime
import os


class FileUtils:
    """Provides simple, reusable file operations."""

    def __init__(self, encoding: str = "utf-8"):
        self.encoding = encoding

    def ensure_directory(self, directory: str) -> None:
        """Create the directory (and parents) if it does not exist."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def file_exists(self, path: str) -> bool:
        """Return True if the given file path exists."""
        return os.path.isfile(path)

    def read_text(self, path: str) -> str:
        """Read the whole text content of a file."""
        with open(path, "r", encoding=self.encoding) as handle:
            return handle.read()

    def write_text(self, path: str, content: str) -> str:
        """Write text content to a file, creating parent directories if needed.

        Returns the absolute path of the written file.
        """
        absolute_path = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute_path))
        with open(absolute_path, "w", encoding=self.encoding) as handle:
            handle.write(content)
        return absolute_path

    def build_timestamped_path(self, directory: str, prefix: str, extension: str) -> str:
        """Build a unique file path such as output/prefix_20240101_120000.txt."""
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{prefix}_{timestamp}.{extension.lstrip('.')}"
        return os.path.join(directory, filename)
