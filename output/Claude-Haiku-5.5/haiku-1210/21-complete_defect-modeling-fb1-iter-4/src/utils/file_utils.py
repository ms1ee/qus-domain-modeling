"""File access helpers (reading employee lists, writing TXT reports)."""

import os
from datetime import datetime


class FileUtils:
    """Reads and writes text files with encoding fallback."""

    READ_ENCODINGS = ("utf-8-sig", "utf-8", "gbk")

    def read_lines(self, path: str) -> list[str]:
        """Return all lines of a text/CSV file.

        Raises FileNotFoundError if the file does not exist and ValueError if
        the content cannot be decoded with any supported encoding.
        """
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在: {path}")
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError("无法解码文件，请使用 UTF-8 或 GBK 编码保存。") from last_error

    def ensure_dir(self, directory: str) -> None:
        """Create the directory (and parents) if it does not exist."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path: str, content: str) -> str:
        """Write text content (UTF-8) to path and return the absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_dir(os.path.dirname(absolute))
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_timestamped_path(self, directory: str, prefix: str, extension: str = ".txt") -> str:
        """Build a unique file path such as output/prefix_20240101_120000.txt."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(directory, f"{prefix}_{stamp}{extension}")
