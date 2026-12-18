"""File reading and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Reads employee lists and writes TXT reports."""

    READ_ENCODINGS = ("utf-8-sig", "gbk")
    WRITE_ENCODING = "utf-8-sig"

    def read_text_lines(self, path):
        """Read a text/CSV file, trying UTF-8 (with BOM) first, then GBK."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding, newline="") as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件。")

    def ensure_directory(self, directory):
        if directory:
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path, content):
        """Write text to path (creating parent directories). Returns absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute))
        with open(absolute, "w", encoding=self.WRITE_ENCODING, newline="\n") as handle:
            handle.write(content)
        return absolute

    def build_timestamped_path(self, directory, prefix, extension):
        """Build a unique timestamped file path inside directory."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"{prefix}_{stamp}"
        candidate = os.path.join(directory, f"{base}.{extension}")
        counter = 1
        while os.path.exists(candidate):
            candidate = os.path.join(directory, f"{base}_{counter}.{extension}")
            counter += 1
        return candidate
