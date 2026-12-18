"""File helper utilities: reading employee lists and saving TXT outputs."""

import os
from datetime import date, datetime


class FileUtils:
    DEFAULT_OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")
    TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"

    def __init__(self):
        pass

    def read_lines(self, path):
        """Read a text file, trying UTF-8 (with BOM) first and GBK as fallback."""
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise OSError(f"Unsupported file encoding: {path}") from last_error

    def _format_when(self, when):
        if when is None:
            when = datetime.now()
        if isinstance(when, str):
            return when
        if isinstance(when, (datetime, date)):
            if isinstance(when, date) and not isinstance(when, datetime):
                when = datetime(when.year, when.month, when.day)
            return when.strftime(self.TIMESTAMP_FORMAT)
        if isinstance(when, (int, float)):
            return datetime.fromtimestamp(when).strftime(self.TIMESTAMP_FORMAT)
        raise TypeError("Unsupported type for 'when'")

    def build_timestamped_filename(self, prefix, extension="txt", when=None):
        """Build a file name such as lottery_report_20250101_120000.txt."""
        ext = str(extension).lstrip(".")
        return f"{prefix}_{self._format_when(when)}.{ext}"

    def save_text(self, content, prefix, extension="txt", directory=None):
        """Write content to a timestamped file and return its absolute path."""
        directory = directory or self.DEFAULT_OUTPUT_DIR
        os.makedirs(directory, exist_ok=True)
        file_name = self.build_timestamped_filename(prefix, extension)
        path = os.path.join(directory, file_name)
        base, ext = os.path.splitext(path)
        counter = 1
        while os.path.exists(path):
            path = f"{base}_{counter}{ext}"
            counter += 1
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)
