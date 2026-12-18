"""File handling helpers: reading employee lists and writing TXT results."""

import os
from datetime import datetime

DEFAULT_OUTPUT_DIR = "output"
READ_ENCODINGS = ("utf-8-sig", "gbk")


class FileUtils:
    """Provides file reading, writing and output path helpers."""

    def __init__(self, output_dir: str = DEFAULT_OUTPUT_DIR):
        self.output_dir = output_dir

    def read_text_lines(self, path: str) -> list[str]:
        """Read a text/CSV file and return its lines.

        Raises FileNotFoundError if the file does not exist and ValueError if
        the file cannot be decoded with any supported encoding.
        """
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(path)
        for encoding in READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text(self, path: str, content: str) -> None:
        """Write text content to a file, creating parent directories if needed."""
        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def build_output_path(self, prefix: str, extension: str = "txt") -> str:
        """Build a unique, timestamped output file path inside the output directory."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = f"{prefix}_{timestamp}"
        path = os.path.join(self.output_dir, f"{base_name}.{extension}")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.output_dir, f"{base_name}_{counter}.{extension}")
            counter += 1
        return path
