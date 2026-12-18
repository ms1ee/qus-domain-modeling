"""File helper utilities for reading employee lists and saving reports."""

import os
from datetime import datetime

DEFAULT_OUTPUT_DIR = "output"


class FileUtils:
    """Helpers for reading and writing text files."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def read_text(self, path: str) -> list[str]:
        """Read a text file and return its lines. Tries UTF-8 first, then GBK."""
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise OSError(f"unsupported file encoding: {last_error}")

    def write_text(self, path: str, content: str) -> str:
        """Write text (UTF-8) to path, creating parent directories. Returns absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def timestamp_filename(self, prefix: str, extension: str = "txt", when: datetime | None = None) -> str:
        """Build a file name such as lottery_report_20240101_120000.txt."""
        when = when or datetime.now()
        return f"{prefix}_{when.strftime('%Y%m%d_%H%M%S')}.{extension}"

    def build_output_path(self, prefix: str, directory: str = DEFAULT_OUTPUT_DIR) -> str:
        """Return a non-existing timestamped path inside the output directory."""
        base_name = self.timestamp_filename(prefix)
        path = os.path.join(directory, base_name)
        counter = 1
        stem, ext = os.path.splitext(base_name)
        while os.path.exists(path):
            path = os.path.join(directory, f"{stem}_{counter}{ext}")
            counter += 1
        return path

    def file_exists(self, path: str) -> bool:
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)
