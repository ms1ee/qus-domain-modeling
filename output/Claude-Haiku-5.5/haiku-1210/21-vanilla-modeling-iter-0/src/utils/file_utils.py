"""File access helpers: reading employee lists and writing result files."""

import os
from datetime import datetime


class FileUtils:
    """Reads employee list files and writes TXT result files."""

    RESULT_FILE_PREFIX = "LotteryResults"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, output_dir=None):
        self._output_dir = output_dir if output_dir else os.getcwd()

    @property
    def output_dir(self):
        return self._output_dir

    def read_text_lines(self, path):
        """Return the lines of a text/CSV file, trying UTF-8 first and GBK second."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise ValueError(f"unable to decode file ({last_error})")

    def generate_result_file_name(self, now=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        moment = now if now is not None else datetime.now()
        return f"{self.RESULT_FILE_PREFIX}_{moment.strftime('%Y%m%d_%H%M%S')}.txt"

    def write_text_file(self, file_name, content):
        """Write text content to the output directory and return the absolute path."""
        os.makedirs(self._output_dir, exist_ok=True)
        path = os.path.join(self._output_dir, file_name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def file_exists(self, path):
        return os.path.isfile(path)
