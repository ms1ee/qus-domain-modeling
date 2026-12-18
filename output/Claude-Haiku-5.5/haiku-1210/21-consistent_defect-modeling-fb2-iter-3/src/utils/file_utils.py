"""File helper utilities: reading employee lists and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and result file naming helpers."""

    ENCODINGS = ("utf-8-sig", "gbk")
    RESULT_FILE_PREFIX = "LotteryResults_"

    def read_text_lines(self, path: str) -> list:
        """Read a text file, trying UTF-8 (with optional BOM) and then GBK."""
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"文件编码无法识别（请使用 UTF-8 或 GBK 编码）：{path}") from last_error

    def write_text(self, path: str, content: str) -> str:
        """Write text content in UTF-8, creating parent directories if needed."""
        absolute_path = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute_path))
        with open(absolute_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute_path

    def ensure_directory(self, directory: str) -> None:
        """Create a directory if it does not exist."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def file_exists(self, path: str) -> bool:
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)

    def build_result_file_name(self, when=None) -> str:
        """Return the file name LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{self.RESULT_FILE_PREFIX}{when:%Y%m%d_%H%M%S}.txt"

    def build_result_path(self, directory: str, when=None) -> str:
        """Return the full path of a result file inside the given directory."""
        return os.path.join(directory, self.build_result_file_name(when))
