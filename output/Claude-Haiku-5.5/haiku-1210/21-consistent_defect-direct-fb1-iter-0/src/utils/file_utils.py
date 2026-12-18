"""File access helpers: reading employee lists and writing result files."""

import datetime
import os


class FileUtils:
    """Reads and writes text files used by the lottery system."""

    RESULT_FILE_PREFIX = "LotteryResults_"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self, base_dir=None):
        # When no base directory is given, the current working directory is
        # resolved at write time rather than at construction time.
        self._base_dir = base_dir

    def _resolve_base_dir(self):
        return self._base_dir if self._base_dir else os.getcwd()

    def read_text(self, path):
        """Read a text file, trying UTF-8 first and GBK as a fallback."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise last_error

    def write_text(self, path, content):
        """Write text content to a file. Relative paths are resolved against the base directory.

        Returns the absolute path of the written file.
        """
        if os.path.isabs(path):
            full_path = path
        else:
            full_path = os.path.join(self._resolve_base_dir(), path)
        full_path = os.path.abspath(full_path)
        directory = os.path.dirname(full_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return full_path

    def build_result_filename(self, when=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.datetime.now()
        return f"{self.RESULT_FILE_PREFIX}{when:%Y%m%d_%H%M%S}.txt"

    def file_exists(self, path):
        return os.path.isfile(path)
