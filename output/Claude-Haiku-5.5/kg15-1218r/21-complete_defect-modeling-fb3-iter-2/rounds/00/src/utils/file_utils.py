"""File reading and writing helpers."""

import os


class FileUtils:
    """Helpers for reading text files and writing TXT output files."""

    READ_ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_lines(self, path):
        """Read a text file and return its lines.

        Raises FileNotFoundError if the file does not exist and ValueError
        if the file cannot be decoded with any supported encoding.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(path)

        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"Unable to decode file: {path}") from last_error

    def write_text(self, path, content):
        """Write text content (UTF-8) to path, creating directories as needed.

        Returns the absolute path of the written file.
        """
        absolute_path = os.path.abspath(path)
        directory = os.path.dirname(absolute_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(absolute_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute_path

    def file_exists(self, path):
        """Return True if path refers to an existing file."""
        return os.path.isfile(path)
