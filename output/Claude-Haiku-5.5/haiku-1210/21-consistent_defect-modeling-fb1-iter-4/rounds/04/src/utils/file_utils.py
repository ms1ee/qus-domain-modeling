"""File access and naming helpers."""

from __future__ import annotations

import datetime
import os


class FileUtils:
    """Reading, writing and naming of files used by the lottery system."""

    ENCODINGS = ("utf-8-sig", "gbk")
    RESULT_PREFIX = "LotteryResults"

    def read_lines(self, path: str) -> list[str]:
        """Read all lines of a text file, trying UTF-8 (with BOM) then GBK."""
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError(f"Unable to decode file: {path}")

    def write_text(self, path: str, content: str) -> None:
        directory = os.path.dirname(path)
        if directory:
            self.ensure_directory(directory)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def ensure_directory(self, directory: str) -> None:
        os.makedirs(directory, exist_ok=True)

    def file_exists(self, path: str) -> bool:
        return os.path.isfile(path)

    def build_result_filename(self, now: datetime.datetime | None = None) -> str:
        moment = now or datetime.datetime.now()
        return f"{self.RESULT_PREFIX}_{moment:%Y%m%d_%H%M%S}.txt"
