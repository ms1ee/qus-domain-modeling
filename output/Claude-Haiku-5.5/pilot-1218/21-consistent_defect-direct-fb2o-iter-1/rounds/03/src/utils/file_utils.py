"""File handling helpers: reading employee files and writing result files."""

import datetime
import os


class FileUtils:
    """Provides file reading, writing and naming helpers."""

    ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_lines(self, path):
        """Read all lines from a text/CSV file, trying several encodings.

        Raises FileNotFoundError if the file does not exist.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as f:
                    return f.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise ValueError(f"无法识别文件编码：{path}") from last_error

    def write_text(self, path, content, encoding="utf-8"):
        """Write text content to a file, creating parent directories if needed.

        Returns the absolute path of the written file.
        """
        abs_path = os.path.abspath(path)
        directory = os.path.dirname(abs_path)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        with open(abs_path, "w", encoding=encoding) as f:
            f.write(content)
        return abs_path

    def generate_timestamp_filename(self, now=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        if now is None:
            now = datetime.datetime.now()
        return f"LotteryResults_{now.strftime('%Y%m%d_%H%M%S')}.txt"
