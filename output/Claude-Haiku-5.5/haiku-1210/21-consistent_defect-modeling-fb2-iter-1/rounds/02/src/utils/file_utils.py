"""File access helpers: reading employee lists and writing result files."""

import os
from datetime import datetime

RESULT_FILE_PREFIX = "LotteryResults"
RESULT_TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"


class FileUtils:
    """Reads and writes text files used by the lottery system."""

    def __init__(self, output_dir="."):
        self._output_dir = output_dir

    @property
    def output_dir(self):
        return self._output_dir

    def read_lines(self, path):
        """Return the lines of a text file.

        UTF-8 (with optional BOM) is tried first, then GBK for files saved by
        Chinese spreadsheet tools. A missing file raises FileNotFoundError.
        """
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise OSError(f"无法识别文件编码：{path}")

    def write_text(self, path, content):
        """Write text content (UTF-8) to path, creating parent folders. Returns path."""
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def build_result_filename(self, when=None):
        """Return a file name like LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when if when is not None else datetime.now()
        return f"{RESULT_FILE_PREFIX}_{when.strftime(RESULT_TIMESTAMP_FORMAT)}.txt"

    def build_result_path(self, when=None):
        """Return the full path of a result file inside the output directory."""
        return os.path.join(self._output_dir, self.build_result_filename(when))
