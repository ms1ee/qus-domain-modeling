"""File helpers: reading employee files and writing timestamped TXT outputs."""

import datetime
import os


class FileUtils:
    """Read and write text files used by the lottery system."""

    ENCODINGS = ("utf-8-sig", "utf-8", "gbk")
    OUTPUT_DIR = "output"

    def read_text_lines(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在: {path}")
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件")

    def write_text(self, path, content):
        """Write text to path (UTF-8), creating directories as needed. Returns the absolute path."""
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_timestamped_name(self, prefix, now=None):
        now = now or datetime.datetime.now()
        return f"{prefix}_{now:%Y%m%d_%H%M%S}.txt"

    def build_output_path(self, prefix, now=None):
        """Return a non-existing path like output/lottery_report_20240101_120000.txt."""
        name = self.build_timestamped_name(prefix, now)
        path = os.path.join(self.OUTPUT_DIR, name)
        counter = 1
        while os.path.exists(path):
            base = name[:-4]
            path = os.path.join(self.OUTPUT_DIR, f"{base}_{counter}.txt")
            counter += 1
        return path
