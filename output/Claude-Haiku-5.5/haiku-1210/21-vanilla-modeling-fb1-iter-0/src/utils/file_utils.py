"""File access helpers: reading employee lists and writing result files."""
import os
from datetime import datetime


class FileUtils:
    """Reads and writes text files used by the lottery system."""

    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_lines(self, file_path):
        """Read a text file and return its lines.

        Raises FileNotFoundError if the file does not exist and ValueError if
        the content cannot be decoded with a supported encoding.
        """
        if not os.path.isfile(file_path):
            raise FileNotFoundError("文件不存在：" + str(file_path))
        with open(file_path, "rb") as handle:
            data = handle.read()
        text = None
        for encoding in self.READ_ENCODINGS:
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码保存。")
        return text.splitlines()

    def write_text(self, file_path, content):
        """Write text content to a file (UTF-8 with BOM) and return its absolute path."""
        directory = os.path.dirname(os.path.abspath(file_path))
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", encoding="utf-8-sig", newline="\n") as handle:
            handle.write(content)
        return os.path.abspath(file_path)

    @staticmethod
    def build_result_file_name(when):
        """Build the result file name LotteryResults_YYYYMMDD_HHMMSS.txt."""
        if when is None:
            when = datetime.now()
        return "LotteryResults_" + when.strftime("%Y%m%d_%H%M%S") + ".txt"

    def file_exists(self, file_path):
        return os.path.isfile(file_path)
