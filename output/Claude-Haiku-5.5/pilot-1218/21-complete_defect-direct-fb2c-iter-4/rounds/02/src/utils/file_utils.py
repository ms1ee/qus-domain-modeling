"""File reading and writing helpers."""

import datetime
import os


class FileUtils:
    """Provides file read/write helpers used across the system."""

    def read_lines(self, path):
        """Read all lines of a text file (UTF-8 with BOM tolerated, falling back to GBK)."""
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法解析文件编码，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text(self, path, content):
        """Write text content (UTF-8) to path, creating directories as needed. Returns absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute))
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def ensure_directory(self, directory):
        if directory:
            os.makedirs(directory, exist_ok=True)

    def build_timestamped_path(self, directory, prefix, extension=".txt"):
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(directory, f"{prefix}_{timestamp}{extension}")

    def file_exists(self, path):
        return os.path.isfile(path)
