"""File handling helpers (standard library only)."""

import datetime
import os
import time


class FileUtils:
    """Provides reading, writing and naming helpers for files."""

    OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_text(self, path):
        """Read a text file, trying several common encodings.

        Raises OSError if the file cannot be read or decoded.
        """
        if not os.path.isfile(path):
            raise OSError(f"文件不存在：{path}")
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise OSError(f"无法解码文件：{last_error}")

    def ensure_directory(self, directory):
        """Create a directory (and parents) if it does not exist."""
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        return directory

    def write_text(self, path, content, encoding="utf-8"):
        """Write text content to a file, creating parent directories.

        Returns the absolute path of the written file.
        """
        parent = os.path.dirname(os.path.abspath(path))
        self.ensure_directory(parent)
        with open(path, "w", encoding=encoding, newline="\n") as handle:
            handle.write(content)
        return os.path.abspath(path)

    @staticmethod
    def _to_datetime(now):
        """Normalise None / datetime / date / struct_time / numeric timestamp."""
        if now is None:
            return datetime.datetime.now()
        if isinstance(now, datetime.datetime):
            return now
        if isinstance(now, datetime.date):
            return datetime.datetime(now.year, now.month, now.day)
        if isinstance(now, time.struct_time):
            return datetime.datetime(*now[:6])
        if isinstance(now, (int, float)) and not isinstance(now, bool):
            return datetime.datetime.fromtimestamp(now)
        if isinstance(now, str):
            for fmt in ("%Y%m%d_%H%M%S", "%Y-%m-%d %H:%M:%S", "%Y%m%d%H%M%S"):
                try:
                    return datetime.datetime.strptime(now, fmt)
                except ValueError:
                    continue
        raise TypeError(f"Unsupported time value: {now!r}")

    def timestamped_filename(self, prefix, ext="txt", now=None):
        """Build a file name such as 'lottery_result_20240101_120000.txt'."""
        moment = self._to_datetime(now)
        stamp = moment.strftime("%Y%m%d_%H%M%S")
        ext = str(ext).lstrip(".")
        return f"{prefix}_{stamp}.{ext}"

    def output_path(self, filename):
        """Return the path of a file inside the output directory."""
        return os.path.join(self.OUTPUT_DIR, filename)

    def file_exists(self, path):
        return os.path.isfile(path)
