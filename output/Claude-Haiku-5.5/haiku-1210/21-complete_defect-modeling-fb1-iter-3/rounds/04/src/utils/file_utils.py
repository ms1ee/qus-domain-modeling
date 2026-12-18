"""File helpers for reading and writing TXT output files."""

import os
from datetime import datetime


class FileUtils:
    """Handles reading and writing of text files used by the system."""

    def __init__(self, output_dir: str = "output"):
        self.output_dir = output_dir

    def read_text(self, path: str) -> str:
        """Read a whole text file using UTF-8 (BOM tolerant)."""
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read()

    def write_text(self, path: str, content: str) -> str:
        """Write text content to path, creating parent directories. Returns absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_timestamped_path(self, prefix: str, extension: str = "txt") -> str:
        """Build a unique timestamped file path inside the output directory."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.path.join(self.output_dir, f"{prefix}_{stamp}")
        candidate = f"{base}.{extension}"
        counter = 1
        while os.path.exists(candidate):
            candidate = f"{base}_{counter}.{extension}"
            counter += 1
        return candidate

    def save_text(self, prefix: str, content: str) -> str:
        """Save content to a new timestamped TXT file and return its absolute path."""
        return self.write_text(self.build_timestamped_path(prefix), content)
