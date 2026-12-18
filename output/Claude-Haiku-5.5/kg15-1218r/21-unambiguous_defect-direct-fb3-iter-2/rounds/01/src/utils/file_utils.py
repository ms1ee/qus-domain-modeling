"""File helpers: reading, writing and timestamped file naming."""

import os
from datetime import datetime


class FileUtils:
    """Common file operations used by the lottery system."""

    def read_text_file(self, path):
        """Read a text file, trying UTF-8 (with BOM handling) first, then GBK."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as handle:
                return handle.read()

    def write_text_file(self, path, content):
        """Write text to a file (UTF-8), creating parent directories if needed.

        Returns the absolute path of the written file.
        """
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    @staticmethod
    def _resolve_timestamp(timestamp):
        if timestamp is None:
            return datetime.now()
        if isinstance(timestamp, datetime):
            return timestamp
        if hasattr(timestamp, "strftime"):
            return datetime(timestamp.year, timestamp.month, timestamp.day)
        if isinstance(timestamp, (int, float)) and not isinstance(timestamp, bool):
            return datetime.fromtimestamp(timestamp)
        if isinstance(timestamp, str):
            text = timestamp.strip()
            for fmt in ("%Y%m%d_%H%M%S", "%Y%m%d%H%M%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
                try:
                    return datetime.strptime(text, fmt)
                except ValueError:
                    continue
        return datetime.now()

    def generate_timestamped_filename(self, prefix, extension="txt", timestamp=None):
        """Build a file name such as lottery_report_20240101_120000.txt."""
        moment = self._resolve_timestamp(timestamp)
        stamp = moment.strftime("%Y%m%d_%H%M%S")
        extension = str(extension).lstrip(".")
        return f"{prefix}_{stamp}.{extension}"

    def file_exists(self, path):
        return os.path.isfile(path)
