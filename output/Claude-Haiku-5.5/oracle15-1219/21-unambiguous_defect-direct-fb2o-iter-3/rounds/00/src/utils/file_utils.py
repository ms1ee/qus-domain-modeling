import os
from datetime import datetime


class FileUtils:
    """File helpers for reading and writing lottery files."""

    def __init__(self, output_dir="output"):
        self.output_dir = output_dir

    def read_text(self, path):
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read()

    def write_text(self, path, content):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def build_timestamped_path(self, prefix, extension=".txt", now=None):
        now = now or datetime.now()
        stamp = now.strftime("%Y%m%d_%H%M%S")
        base = os.path.join(self.output_dir, f"{prefix}_{stamp}")
        path = base + extension
        counter = 1
        while os.path.exists(path):
            path = f"{base}_{counter}{extension}"
            counter += 1
        return path

    def save_timestamped_text(self, prefix, content):
        path = self.build_timestamped_path(prefix)
        return self.write_text(path, content)
