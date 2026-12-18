"""File helper utilities used across the lottery system."""

import datetime
import os


class FileUtils:
    """Simple file reading and writing helpers."""

    ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def file_exists(self, path):
        """Return True if the given path is an existing regular file."""
        return os.path.isfile(path)

    def read_lines(self, path):
        """Read a text file and return its lines without newline characters.

        Raises FileNotFoundError if the file does not exist and ValueError if
        the content cannot be decoded with any supported encoding.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise ValueError(f"unsupported file encoding: {last_error}")

    def ensure_dir(self, directory):
        """Create the directory (and parents) if it does not exist."""
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path, content, encoding="utf-8"):
        """Write text content to a file, creating parent directories.

        Returns the absolute path of the written file.
        """
        absolute = os.path.abspath(path)
        self.ensure_dir(os.path.dirname(absolute))
        with open(absolute, "w", encoding=encoding) as handle:
            handle.write(content)
        return absolute

    def timestamp(self):
        """Return a filesystem-safe timestamp string."""
        return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

    def now_text(self):
        """Return a human-readable current time string."""
        return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
