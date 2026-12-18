"""File reading and result-file helpers."""

import os
from datetime import datetime


class FileUtils:
    """Reads employee lists and writes result TXT files."""

    ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_lines(self, path):
        """Read all lines of a text/CSV file, trying several common encodings."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"无法识别文件编码：{last_error}")

    def write_text(self, path, content):
        """Write text content to the given path (UTF-8)."""
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def build_result_filename(self, now=None):
        """Return the file name LotteryResults_YYYYMMDD_HHMMSS.txt."""
        moment = now if now is not None else datetime.now()
        return f"LotteryResults_{moment.strftime('%Y%m%d_%H%M%S')}.txt"

    def save_results(self, content, directory=None, now=None):
        """Save result content to a timestamped TXT file and return its path."""
        target_dir = directory if directory else os.getcwd()
        path = os.path.join(target_dir, self.build_result_filename(now))
        return self.write_text(path, content)
