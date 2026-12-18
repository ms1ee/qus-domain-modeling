"""File reading and writing helpers."""

import os
from datetime import datetime

DEFAULT_OUTPUT_DIR = "lottery_output"


class FileUtils:
    def __init__(self, output_dir=DEFAULT_OUTPUT_DIR):
        self.output_dir = output_dir

    def read_lines(self, path) -> list:
        with open(path, "rb") as handle:
            data = handle.read()
        for encoding in ("utf-8-sig", "gbk"):
            try:
                return data.decode(encoding).splitlines()
            except UnicodeDecodeError:
                continue
        raise OSError(f"无法识别文件编码：{path}")

    def write_text(self, path, content) -> str:
        abs_path = os.path.abspath(path)
        directory = os.path.dirname(abs_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(abs_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return abs_path

    def generate_filename(self, prefix) -> str:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"{prefix}_{timestamp}"
        candidate = os.path.join(self.output_dir, f"{base}.txt")
        counter = 1
        while os.path.exists(candidate):
            candidate = os.path.join(self.output_dir, f"{base}_{counter}.txt")
            counter += 1
        return candidate
