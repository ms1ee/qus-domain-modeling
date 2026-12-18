"""File helpers: reading employee lists and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """File system helpers used by the lottery system."""

    DEFAULT_OUTPUT_DIR = "output"
    FILE_PREFIX = "LotteryResults_"
    FILE_SUFFIX = ".txt"

    def read_text_lines(self, path: str) -> list[str]:
        """Read a text file, trying UTF-8 (with BOM handling) first, then GBK.

        Raises OSError if the file cannot be read or decoded.
        """
        with open(path, "rb") as handle:
            raw = handle.read()
        for encoding in ("utf-8-sig", "gbk"):
            try:
                return raw.decode(encoding).splitlines()
            except UnicodeDecodeError:
                continue
        raise OSError("文件编码无法识别，请使用 UTF-8 或 GBK 编码")

    def write_text(self, path: str, content: str) -> None:
        """Write text content to the given path, creating parent directories."""
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def build_result_filename(self, now: datetime | None = None) -> str:
        """Return file name in the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now or datetime.now()
        return f"{self.FILE_PREFIX}{current.strftime('%Y%m%d_%H%M%S')}{self.FILE_SUFFIX}"

    def build_result_path(self, output_dir: str | None = None, now: datetime | None = None) -> str:
        """Return the full path for a new result file."""
        directory = output_dir or self.DEFAULT_OUTPUT_DIR
        return os.path.join(directory, self.build_result_filename(now))

    def file_exists(self, path: str) -> bool:
        """Return True if the path points to an existing file."""
        return os.path.isfile(path)
