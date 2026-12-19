"""File reading and writing helpers."""
import os
from datetime import datetime


class FileUtils:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.path.join(os.getcwd(), "output")

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with BOM support) first and GBK as fallback."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as handle:
                return handle.read()

    def ensure_dir(self, directory):
        os.makedirs(directory, exist_ok=True)

    def build_output_path(self, prefix, extension="txt"):
        self.ensure_dir(self.output_dir)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.{extension}")

    def write_text(self, path, content):
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_dir(directory)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)
