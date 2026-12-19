"""File helper utilities used by the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and path helpers."""

    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def file_exists(self, path: str) -> bool:
        return os.path.isfile(path)

    def read_lines(self, path: str) -> list:
        """Read all lines of a text file, trying UTF-8 first and GBK second."""
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.readlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法解码文件，请使用 UTF-8 或 GBK 编码保存文件")

    def write_text(self, path: str, content: str) -> str:
        """Write text content (UTF-8) to path, creating directories if needed."""
        absolute_path = os.path.abspath(path)
        directory = os.path.dirname(absolute_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute_path

    def timestamped_path(self, directory: str, prefix: str, extension: str = "txt") -> str:
        """Build a unique timestamped file path inside directory."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        candidate = os.path.join(directory, f"{prefix}_{timestamp}.{extension}")
        counter = 1
        while os.path.exists(candidate):
            candidate = os.path.join(directory, f"{prefix}_{timestamp}_{counter}.{extension}")
            counter += 1
        return candidate
