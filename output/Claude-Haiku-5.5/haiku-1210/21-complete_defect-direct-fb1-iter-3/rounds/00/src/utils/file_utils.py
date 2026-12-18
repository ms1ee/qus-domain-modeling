"""File helper utilities: reading employee files and writing TXT outputs."""

import os
from datetime import datetime


class FileUtils:
    """Reads text files and writes UTF-8 TXT outputs into an output directory."""

    READ_ENCODINGS = ("utf-8-sig", "utf-8", "gbk")
    WRITE_ENCODING = "utf-8-sig"

    def __init__(self, output_dir: str = None) -> None:
        self.output_dir = output_dir or os.path.join(os.getcwd(), "output")

    def read_lines(self, path: str) -> list:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在: {path}")
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码。")

    def ensure_dir(self, directory: str) -> None:
        os.makedirs(directory, exist_ok=True)

    def write_text(self, path: str, content: str) -> None:
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_dir(directory)
        with open(path, "w", encoding=self.WRITE_ENCODING, newline="\n") as handle:
            handle.write(content)

    def save_text(self, content: str, prefix: str, directory: str = None) -> str:
        """Save content as <prefix>_<timestamp>.txt and return the absolute path."""
        target_dir = directory or self.output_dir
        self.ensure_dir(target_dir)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"{prefix}_{stamp}"
        path = os.path.join(target_dir, base + ".txt")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(target_dir, f"{base}_{counter}.txt")
            counter += 1
        self.write_text(path, content)
        return os.path.abspath(path)
