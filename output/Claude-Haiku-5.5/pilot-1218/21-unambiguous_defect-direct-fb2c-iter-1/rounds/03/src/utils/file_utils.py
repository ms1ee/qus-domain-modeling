"""File helper utilities: reading employee files and writing reports."""

import datetime
import os


class FileUtils:
    """Helpers for reading and writing text files."""

    DEFAULT_OUTPUT_DIR = "output"
    RESULT_FILE_PREFIX = "LotteryResults"

    def read_lines(self, path: str) -> list:
        """Read a text file, trying UTF-8 first and GBK as a fallback."""
        last_error = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise UnicodeDecodeError(
            last_error.encoding,
            last_error.object,
            last_error.start,
            last_error.end,
            "无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件",
        )

    def write_text(self, path: str, content: str) -> None:
        """Write text content to a file, creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def timestamped_filename(self, prefix: str = None, when: datetime.datetime = None) -> str:
        """Build a file name such as LotteryResults_20240101_120000.txt."""
        prefix = prefix or self.RESULT_FILE_PREFIX
        when = when or datetime.datetime.now()
        return f"{prefix}_{when:%Y%m%d_%H%M%S}.txt"

    def build_output_path(self, prefix: str = None, directory: str = None) -> str:
        """Build a unique timestamped output path inside the output directory."""
        directory = directory or self.DEFAULT_OUTPUT_DIR
        filename = self.timestamped_filename(prefix)
        path = os.path.join(directory, filename)
        counter = 1
        base, ext = os.path.splitext(path)
        while os.path.exists(path):
            path = f"{base}_{counter}{ext}"
            counter += 1
        return path
