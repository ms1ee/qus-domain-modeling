"""File access helpers: reading employee lists and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Reads text files and writes timestamped result files."""

    FILE_PREFIX = "LotteryResults"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_lines(self, path: str) -> list[str]:
        """Read all lines of a text file.

        Raises FileNotFoundError if the file does not exist and ValueError if
        the file cannot be decoded with any supported encoding.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("unsupported file encoding")

    def write_text(self, path: str, content: str) -> None:
        """Write text content to a file encoded in UTF-8."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def build_filename(self, when: datetime | None = None) -> str:
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{self.FILE_PREFIX}_{when:%Y%m%d_%H%M%S}.txt"

    def build_output_path(self, directory: str | None = None,
                          when: datetime | None = None) -> str:
        """Return the full output path for a result file."""
        directory = directory or os.getcwd()
        return os.path.join(directory, self.build_filename(when))

    def file_exists(self, path: str) -> bool:
        """Return True if the path points to an existing file."""
        return os.path.isfile(path)
