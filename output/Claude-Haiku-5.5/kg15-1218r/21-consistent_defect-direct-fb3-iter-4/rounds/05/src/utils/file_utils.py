"""File helper utilities."""

import datetime
import os


class FileUtils:
    """Reads, writes and names files used by the lottery system."""

    READ_ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_text(self, path: str) -> str:
        """Read a text file, trying several common encodings."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"无法识别文件编码: {last_error}")

    def write_text(self, path: str, content: str) -> None:
        """Write text content to a file, creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_dir(directory)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)

    def ensure_dir(self, directory: str) -> None:
        """Create a directory if it does not exist."""
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def file_exists(self, path: str) -> bool:
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)

    def build_result_filename(self, now: datetime.datetime | None = None) -> str:
        """Build a file name of the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        now = now or datetime.datetime.now()
        return f"LotteryResults_{now:%Y%m%d_%H%M%S}.txt"
