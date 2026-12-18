"""File helper utilities."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for reading and writing text files."""

    DEFAULT_RESULTS_DIR = "results"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_text(self, path: str) -> str:
        """Read a text file, trying UTF-8 (with BOM support) then GBK."""
        last_error: UnicodeDecodeError | None = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error  # type: ignore[misc]

    def write_text(self, path: str, content: str) -> str:
        """Write text (UTF-8) to path, creating directories as needed. Returns absolute path."""
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_timestamped_path(self, prefix: str, directory: str | None = None,
                               extension: str = "txt") -> str:
        """Build a unique timestamped file path inside the results directory."""
        directory = directory or self.DEFAULT_RESULTS_DIR
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.path.join(directory, f"{prefix}_{stamp}")
        path = f"{base}.{extension}"
        counter = 1
        while os.path.exists(path):
            path = f"{base}_{counter}.{extension}"
            counter += 1
        return os.path.abspath(path)

    def file_exists(self, path: str) -> bool:
        return os.path.isfile(path)
