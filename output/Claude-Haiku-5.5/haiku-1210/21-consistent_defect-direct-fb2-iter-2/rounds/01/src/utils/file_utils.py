"""File handling helpers for reading employee lists and writing result files."""

import os
from datetime import datetime
from typing import List, Optional


class FileUtils:
    """Provides text file read/write helpers and result file naming."""

    ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_text(self, path: str) -> List[str]:
        """Read a text file and return its lines.

        Tries several common encodings (UTF-8 with BOM, GBK, UTF-8).
        Raises FileNotFoundError if the file does not exist and ValueError
        if the encoding cannot be recognized.
        """
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError(f"无法识别文件编码：{path}")

    def write_text(self, path: str, content: str) -> str:
        """Write content to a UTF-8 text file, creating parent directories.

        Returns the absolute path of the written file.
        """
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def generate_result_filename(self, now: Optional[datetime] = None) -> str:
        """Return a file name in the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now or datetime.now()
        return f"LotteryResults_{current.strftime('%Y%m%d_%H%M%S')}.txt"
