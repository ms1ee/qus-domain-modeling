"""File reading, writing and naming helpers."""

import datetime
import os


class FileUtils:
    """Provides file I/O helpers."""

    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_lines(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("Unable to decode file with supported encodings.")

    def write_text(self, path, content):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def make_result_filename(self, when=None):
        when = when or datetime.datetime.now()
        return when.strftime("LotteryResults_%Y%m%d_%H%M%S.txt")

    def get_output_path(self, filename):
        return os.path.join(os.getcwd(), filename)
