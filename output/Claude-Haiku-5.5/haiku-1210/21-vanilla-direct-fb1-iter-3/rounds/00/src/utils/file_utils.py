"""File input/output helpers."""

import datetime
import os


class FileUtils:
    """Handles reading employee lists and writing result files."""

    REPORT_PREFIX = "LotteryResults"

    def read_lines(self, path):
        """Read a text/CSV file and return its lines (UTF-8 or GBK)."""
        with open(path, "rb") as f:
            data = f.read()
        text = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ValueError("无法识别文件编码，请使用UTF-8或GBK编码")
        return text.splitlines()

    def build_report_filename(self, when=None):
        """Build file name LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.datetime.now()
        return f"{self.REPORT_PREFIX}_{when.strftime('%Y%m%d_%H%M%S')}.txt"

    def write_report(self, content, directory=None, when=None):
        """Write report text to a timestamped TXT file and return its absolute path."""
        directory = directory or os.getcwd()
        os.makedirs(directory, exist_ok=True)
        path = os.path.abspath(os.path.join(directory, self.build_report_filename(when)))
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return path

    def file_exists(self, path):
        """Return True if the given path is an existing file."""
        return os.path.isfile(path)
