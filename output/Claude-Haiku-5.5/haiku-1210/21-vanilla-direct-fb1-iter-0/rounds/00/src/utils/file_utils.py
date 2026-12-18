"""File helper utilities for reading, writing and naming files."""

import os
from datetime import datetime


class FileUtils:
    """Provides file reading, writing and result file naming helpers."""

    SUPPORTED_ENCODINGS = ("utf-8-sig", "gbk", "utf-8")
    RESULT_PREFIX = "LotteryResults"

    def read_lines(self, file_path: str) -> list[str]:
        """Read all lines from a text/CSV file, trying several encodings."""
        if not file_path:
            raise ValueError("文件路径不能为空。")
        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"文件不存在：{file_path}")

        for encoding in self.SUPPORTED_ENCODINGS:
            try:
                with open(file_path, "r", encoding=encoding) as handle:
                    return [line.rstrip("\r\n") for line in handle]
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text(self, file_path: str, content: str) -> str:
        """Write text content to a file (UTF-8) and return its absolute path."""
        absolute_path = os.path.abspath(file_path)
        directory = os.path.dirname(absolute_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute_path

    def build_result_filename(self, now: datetime | None = None) -> str:
        """Return a result file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now or datetime.now()
        return f"{self.RESULT_PREFIX}_{current.strftime('%Y%m%d_%H%M%S')}.txt"

    def build_result_path(self, directory: str | None = None, now: datetime | None = None) -> str:
        """Return the full path for a new result file inside the given directory."""
        base_dir = directory or os.getcwd()
        return os.path.join(base_dir, self.build_result_filename(now))
