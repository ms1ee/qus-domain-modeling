"""File helpers: reading employee lists and writing result files."""

import datetime
import os


class FileUtils:
    """Handles reading input files and writing TXT result reports."""

    RESULT_FILE_PREFIX = "LotteryResults_"
    RESULT_FILE_SUFFIX = ".txt"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir=None):
        self._output_dir = output_dir or os.getcwd()

    @property
    def output_dir(self):
        return self._output_dir

    def read_lines(self, path):
        """Read a text file and return its lines. Tries UTF-8 first, then GBK."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        with open(path, "rb") as f:
            data = f.read()
        for encoding in self.READ_ENCODINGS:
            try:
                return data.decode(encoding).splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码。")

    def build_result_file_name(self, now=None):
        """Build a name in the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        now = now or datetime.datetime.now()
        return f"{self.RESULT_FILE_PREFIX}{now:%Y%m%d_%H%M%S}{self.RESULT_FILE_SUFFIX}"

    def write_text(self, file_name, content):
        """Write text content (UTF-8) into the output directory. Returns the absolute path."""
        os.makedirs(self._output_dir, exist_ok=True)
        path = os.path.join(self._output_dir, file_name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return os.path.abspath(path)
