"""File reading, writing and timestamped file naming helpers."""

import os
from datetime import datetime


class FileUtils:
    """Helper class for file input/output operations."""

    DEFAULT_OUTPUT_DIR = "lottery_results"
    ENCODINGS = ("utf-8-sig", "gbk", "utf-8")
    RESULT_PREFIX = "lottery_results"

    def read_lines(self, path):
        """Read all lines of a text file, trying several common encodings.

        Raises FileNotFoundError if the file does not exist and ValueError if
        the encoding cannot be recognised.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text(self, path, content):
        """Write text content (UTF-8) to path, creating directories if needed.

        Returns the absolute path of the written file.
        """
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_file_name(self, prefix, extension=".txt", timestamp=None):
        """Build a timestamped file name, e.g. lottery_results_20250101_120000.txt.

        The timestamp format is YYYYMMDD_HHMMSS. The extension may be given
        with or without a leading dot. The timestamp may be a datetime or a
        preformatted string.
        """
        if timestamp is None:
            moment_text = datetime.now().strftime("%Y%m%d_%H%M%S")
        elif isinstance(timestamp, str):
            moment_text = timestamp
        else:
            moment_text = timestamp.strftime("%Y%m%d_%H%M%S")
        if not extension.startswith("."):
            extension = "." + extension
        return "{}_{}{}".format(prefix, moment_text, extension)

    def save_text(self, content, prefix, directory=None):
        """Save content to a timestamped TXT file and return its absolute path.

        If directory is None, the default output directory is used. Pass "."
        to save in the current working directory.
        """
        target_dir = self.DEFAULT_OUTPUT_DIR if directory is None else directory
        path = os.path.join(target_dir, self.build_file_name(prefix, ".txt"))
        return self.write_text(path, content)
