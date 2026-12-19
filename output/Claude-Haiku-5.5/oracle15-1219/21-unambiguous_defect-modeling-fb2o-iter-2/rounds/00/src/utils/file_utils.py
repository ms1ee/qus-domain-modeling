"""File handling helpers: reading employee files and writing timestamped outputs."""

import datetime
import os


class FileUtils:
    """Provides text file reading/writing helpers with encoding fallback."""

    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def __init__(self):
        pass

    def read_text(self, path: str) -> str:
        """Read a text file, trying UTF-8 (with BOM support) and then GBK.

        Raises FileNotFoundError if the file does not exist and ValueError if
        the content cannot be decoded with any supported encoding.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        with open(path, "rb") as handle:
            raw = handle.read()
        for encoding in self.READ_ENCODINGS:
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("unsupported encoding")

    def ensure_directory(self, directory: str) -> None:
        """Create a directory (and parents) if it does not exist."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def build_timestamped_filename(self, prefix: str, extension: str = "txt",
                                   now: datetime.datetime | None = None) -> str:
        """Build a file name such as lottery_report_20240101_120000.txt."""
        current = now or datetime.datetime.now()
        return f"{prefix}_{current.strftime('%Y%m%d_%H%M%S')}.{extension}"

    def write_text(self, path: str, content: str) -> str:
        """Write UTF-8 text to the given path and return the absolute path."""
        absolute = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(absolute))
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def save_timestamped_text(self, directory: str, prefix: str, content: str) -> str:
        """Save content into directory using a timestamped file name.

        If a file with the same name already exists (same second), a numeric
        suffix is appended so that no existing file is overwritten.
        """
        self.ensure_directory(directory)
        filename = self.build_timestamped_filename(prefix)
        base, ext = os.path.splitext(filename)
        path = os.path.join(directory, filename)
        counter = 1
        while os.path.exists(path):
            path = os.path.join(directory, f"{base}_{counter}{ext}")
            counter += 1
        return self.write_text(path, content)
