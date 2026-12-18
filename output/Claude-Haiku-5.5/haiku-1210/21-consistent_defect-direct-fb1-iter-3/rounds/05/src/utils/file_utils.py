"""File reading, writing and naming helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helpers for reading employee files and writing reports."""

    ENCODINGS = ("utf-8-sig", "utf-8", "gbk")

    def read_text_lines(self, path: str) -> list:
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码") from last_error

    def write_text(self, path: str, content: str) -> str:
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    @staticmethod
    def build_timestamped_filename(prefix: str, when=None) -> str:
        when = when or datetime.now()
        return f"{prefix}_{when:%Y%m%d_%H%M%S}.txt"
