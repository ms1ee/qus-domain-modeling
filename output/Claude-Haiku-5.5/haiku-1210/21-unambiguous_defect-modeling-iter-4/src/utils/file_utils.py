"""File system helpers for exporting reports."""

import os
from datetime import datetime


class FileUtils:
    """Writes TXT exports with timestamped, collision-free file names."""

    DEFAULT_OUTPUT_DIR = "lottery_output"

    def __init__(self, output_dir: str | None = None):
        self.output_dir = output_dir or self.DEFAULT_OUTPUT_DIR

    def ensure_directory(self, directory: str) -> None:
        os.makedirs(directory, exist_ok=True)

    def build_timestamped_filename(self, prefix: str, extension: str = "txt",
                                   timestamp: datetime | None = None) -> str:
        moment = timestamp or datetime.now()
        return f"{prefix}_{moment:%Y%m%d_%H%M%S}.{extension}"

    def unique_path(self, file_name: str) -> str:
        path = os.path.join(self.output_dir, file_name)
        base, extension = os.path.splitext(path)
        counter = 1
        candidate = path
        while os.path.exists(candidate):
            candidate = f"{base}_{counter}{extension}"
            counter += 1
        return candidate

    def write_text(self, path: str, content: str) -> str:
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(directory)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def save_timestamped_text(self, prefix: str, content: str) -> str:
        file_name = self.build_timestamped_filename(prefix, "txt")
        path = self.unique_path(file_name)
        return self.write_text(path, content)
