"""File helper utilities: reading input files and writing TXT outputs."""

import os
import time
from datetime import datetime


class FileUtils:
    """Reads text files (UTF-8 or GBK) and writes TXT output files."""

    def __init__(self, output_dir: str | None = None) -> None:
        self.output_dir = output_dir or os.path.join(os.getcwd(), "output")

    def read_lines(self, path: str) -> list[str]:
        """Read all lines of a text file, trying UTF-8 first and then GBK."""
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError(f"无法识别文件编码：{path}")

    def build_timestamped_name(self, prefix: str) -> str:
        """Create a file name in the form prefix_YYYYMMDD_HHMMSS.txt."""
        return f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}.txt"

    def write_text(self, filename: str, content: str) -> str:
        """Write content into output_dir/filename (overwriting) and return the absolute path."""
        os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.join(self.output_dir, filename)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def save_timestamped(self, prefix: str, content: str) -> str:
        """
        Save content as prefix_YYYYMMDD_HHMMSS.txt. If that name already exists,
        wait until the timestamp changes so the name keeps the exact format
        and no existing file is overwritten. Returns the absolute path.
        """
        os.makedirs(self.output_dir, exist_ok=True)
        filename = self.build_timestamped_name(prefix)
        while os.path.exists(os.path.join(self.output_dir, filename)):
            time.sleep(0.2)
            filename = self.build_timestamped_name(prefix)
        return self.write_text(filename, content)
