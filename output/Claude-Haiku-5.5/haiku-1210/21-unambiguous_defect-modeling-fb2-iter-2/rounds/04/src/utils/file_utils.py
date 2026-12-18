"""File reading and timestamped TXT export helpers."""

import datetime
import os


class FileUtils:
    """Reads employee list files and writes TXT exports."""

    def __init__(self, output_dir=None):
        self._output_dir = output_dir or os.getcwd()

    @property
    def output_dir(self):
        return self._output_dir

    def read_lines(self, path):
        """Read a text/CSV file and return its lines. Supports UTF-8 (with/without BOM) and GBK."""
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        with open(path, "rb") as handle:
            raw = handle.read()
        text = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码。")
        return text.splitlines()

    @staticmethod
    def build_timestamped_name(prefix, extension="txt", now=None):
        """Build a file name such as lottery_result_20240101_120000.txt."""
        now = now or datetime.datetime.now()
        return f"{prefix}_{now:%Y%m%d_%H%M%S}.{extension}"

    def _unique_path(self, file_name):
        """Return a path in the output directory that does not overwrite an existing file."""
        base, ext = os.path.splitext(file_name)
        path = os.path.join(self._output_dir, file_name)
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self._output_dir, f"{base}_{counter}{ext}")
            counter += 1
        return path

    def write_text(self, file_name, content):
        """Write content to the output directory and return the absolute path."""
        os.makedirs(self._output_dir, exist_ok=True)
        path = self._unique_path(file_name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def save_timestamped_text(self, prefix, content):
        """Write content to a timestamped TXT file and return its path."""
        return self.write_text(self.build_timestamped_name(prefix), content)
