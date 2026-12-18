import os
from datetime import datetime


class FileUtils:
    READ_ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_lines(self, path):
        """Read all lines of a text file, trying several common encodings."""
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"unable to decode file with supported encodings: {last_error}")

    def write_text(self, path, content):
        """Write text content (UTF-8) and return the absolute path of the written file."""
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    @staticmethod
    def build_timestamp_filename(prefix, now=None, extension=".txt"):
        now = now or datetime.now()
        return f"{prefix}_{now:%Y%m%d_%H%M%S}{extension}"

    @staticmethod
    def file_exists(path):
        return os.path.isfile(path)
