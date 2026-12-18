"""File access helpers used by the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Reads and writes text files, and builds output paths."""

    DEFAULT_ENCODINGS = ("utf-8-sig", "gbk")
    RESULT_FILE_PREFIX = "lottery_result"

    def __init__(self, base_dir=None):
        self.base_dir = base_dir or os.path.join(os.getcwd(), "output")

    def ensure_directory(self, path):
        """Create a directory (including parents) if it does not exist."""
        os.makedirs(path, exist_ok=True)
        return path

    def file_exists(self, path):
        return os.path.isfile(path)

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with BOM support) and then GBK."""
        last_error = None
        for encoding in self.DEFAULT_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise UnicodeDecodeError(
            last_error.encoding,
            last_error.object,
            last_error.start,
            last_error.end,
            "unsupported file encoding (expected UTF-8 or GBK)",
        )

    def read_lines(self, path):
        """Return the lines of a text file without trailing newlines."""
        return self.read_text(path).splitlines()

    def write_text(self, path, content, encoding="utf-8"):
        """Write text to a file, creating parent directories when needed."""
        absolute = os.path.abspath(path)
        parent = os.path.dirname(absolute)
        if parent:
            self.ensure_directory(parent)
        with open(absolute, "w", encoding=encoding) as handle:
            handle.write(content)
        return absolute

    def build_timestamped_path(self, prefix=None, extension=".txt"):
        """Build a unique path named <prefix>_YYYYMMDD_HHMMSS<extension>.

        If a file with that name already exists, a numeric suffix
        (_1, _2, ...) is appended before the extension.
        """
        prefix = prefix or self.RESULT_FILE_PREFIX
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        candidate = os.path.join(self.base_dir, f"{prefix}_{stamp}{extension}")
        counter = 1
        while os.path.exists(candidate):
            candidate = os.path.join(self.base_dir, f"{prefix}_{stamp}_{counter}{extension}")
            counter += 1
        return candidate
