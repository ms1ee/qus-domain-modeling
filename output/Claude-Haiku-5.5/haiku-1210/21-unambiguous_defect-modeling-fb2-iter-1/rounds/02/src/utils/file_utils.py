"""File reading and timestamped writing helpers."""

import datetime
import os
import time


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
        """Build a name of the form <prefix>_YYYYMMDD_HHMMSS.<extension>."""
        when = when or datetime.datetime.now()
        return f"{prefix}_{when.strftime('%Y%m%d_%H%M%S')}.{extension}"

    def write_text(self, path, content):
        """Write text (UTF-8) to path, creating parent directories. Returns absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def save_timestamped(self, prefix, content):
        """Save content to output_dir/<prefix>_<timestamp>.txt and return its path.

        If a file with the same timestamp already exists, wait until the clock
        moves to the next second so that no existing file is overwritten and
        the name keeps the exact timestamp format.
        """
        os.makedirs(self.output_dir, exist_ok=True)
        when = datetime.datetime.now()
        filename = self.build_timestamped_name(prefix, "txt", when)
        path = os.path.join(self.output_dir, filename)
        while os.path.exists(path):
            time.sleep(0.2)
            when = datetime.datetime.now()
            filename = self.build_timestamped_name(prefix, "txt", when)
            path = os.path.join(self.output_dir, filename)
        return self.write_text(path, content)
