"""File system helpers: reading employee lists and writing timestamped TXT files."""

import os
import time
from datetime import datetime


class FileUtils:
    """Common file operations used across the application."""

    # Empty string means the current working directory.
    DEFAULT_OUTPUT_DIR = ""
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir=None):
        self.output_dir = self.DEFAULT_OUTPUT_DIR if output_dir is None else output_dir

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with BOM handling) and then GBK."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"无法识别文件编码（支持UTF-8或GBK）：{path}") from last_error

    def write_text(self, path, content, encoding="utf-8"):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding=encoding) as handle:
            handle.write(content)
        return os.path.abspath(path)

    def ensure_dir(self, path=None):
        target = path or self.output_dir
        if target:
            os.makedirs(target, exist_ok=True)
        return target

    def timestamped_path(self, prefix, extension="txt", directory=None, when=None):
        """Build a path such as lottery_report_20240101_120000.txt.

        The name strictly follows prefix_YYYYMMDD_HHMMSS.ext. If a file with that
        name already exists, the function waits until the next second so that a
        fresh timestamp is used instead of adding a suffix.
        """
        target_dir = self.output_dir if directory is None else directory
        current = when
        while True:
            stamp_time = current or datetime.now()
            name = f"{prefix}_{stamp_time.strftime('%Y%m%d_%H%M%S')}.{extension}"
            path = os.path.join(target_dir, name) if target_dir else name
            if not os.path.exists(path):
                return path
            if current is not None:
                # A fixed timestamp was supplied and collides; cannot retry meaningfully.
                raise FileExistsError(f"File already exists: {path}")
            time.sleep(max(0.0, 1.0 - datetime.now().microsecond / 1_000_000) + 0.01)
