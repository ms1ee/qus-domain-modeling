"""File helpers: reading employee lists and writing TXT output files."""

import os
from datetime import datetime


class FileUtils:
    """Encapsulates file reading/writing used across the lottery system."""

    DEFAULT_OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_text(self, path: str) -> str:
        """Read a text file, trying UTF-8 (with optional BOM) and then GBK.

        Raises:
            OSError: if the file cannot be opened.
            ValueError: if the file encoding is not recognised.
        """
        with open(path, "rb") as handle:
            raw = handle.read()
        for encoding in self.READ_ENCODINGS:
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码保存文件")

    def write_text(self, path: str, content: str, encoding: str = "utf-8") -> str:
        """Write text to a file (creating parent directories) and return its absolute path."""
        abs_path = os.path.abspath(path)
        self.ensure_dir(os.path.dirname(abs_path))
        with open(abs_path, "w", encoding=encoding) as handle:
            handle.write(content)
        return abs_path

    def ensure_dir(self, directory: str) -> None:
        """Create a directory if it does not exist yet."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def file_exists(self, path: str) -> bool:
        """Return True if the given path is an existing regular file."""
        return os.path.isfile(path)

    def build_output_path(self, prefix: str, output_dir: str = None) -> str:
        """Build a unique timestamped TXT file path inside the output directory."""
        directory = output_dir if output_dir else self.DEFAULT_OUTPUT_DIR
        self.ensure_dir(directory)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        candidate = os.path.join(directory, f"{prefix}_{timestamp}.txt")
        counter = 1
        while os.path.exists(candidate):
            candidate = os.path.join(directory, f"{prefix}_{timestamp}_{counter}.txt")
            counter += 1
        return os.path.abspath(candidate)
