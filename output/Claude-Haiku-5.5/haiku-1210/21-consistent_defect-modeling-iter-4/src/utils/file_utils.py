"""File reading and result-file writing helpers."""
import os
from datetime import datetime


class FileUtils:
    """Handles reading employee files and writing TXT result files."""

    SUPPORTED_ENCODINGS = ("utf-8-sig", "gbk")
    RESULT_FILE_PREFIX = "LotteryResults_"

    def read_text(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in self.SUPPORTED_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text(self, path, content):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def generate_result_filename(self, now=None):
        now = now or datetime.now()
        return f"{self.RESULT_FILE_PREFIX}{now.strftime('%Y%m%d_%H%M%S')}.txt"

    def save_text_report(self, content, directory=None, now=None):
        directory = directory or os.getcwd()
        path = os.path.join(directory, self.generate_result_filename(now))
        return self.write_text(path, content)
