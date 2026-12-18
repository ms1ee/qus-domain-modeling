"""File reading and timestamped writing helpers."""

import datetime
import os


class FileUtils:
    """Reads employee lists and writes TXT output files."""

    DEFAULT_OUTPUT_DIR = "output"

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or self.DEFAULT_OUTPUT_DIR

    def read_lines(self, path):
        """Read all lines of a text/CSV file, trying common encodings."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件。")

    def build_timestamped_name(self, prefix, extension="txt", when=None):
        when = when or datetime.datetime.now()
        return f"{prefix}_{when.strftime('%Y%m%d_%H%M%S')}.{extension}"

    def unique_path(self, directory, filename):
        """Avoid overwriting an existing file by appending a counter."""
        base, ext = os.path.splitext(filename)
        candidate = os.path.join(directory, filename)
        counter = 1
        while os.path.exists(candidate):
            candidate = os.path.join(directory, f"{base}_{counter}{ext}")
            counter += 1
        return candidate

    def write_text(self, path, content):
        """Write text (UTF-8) to path, creating parent directories. Returns absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def save_timestamped(self, prefix, content):
        """Save content to output_dir/<prefix>_<timestamp>.txt and return its path."""
        os.makedirs(self.output_dir, exist_ok=True)
        filename = self.build_timestamped_name(prefix, "txt")
        path = self.unique_path(self.output_dir, filename)
        return self.write_text(path, content)
