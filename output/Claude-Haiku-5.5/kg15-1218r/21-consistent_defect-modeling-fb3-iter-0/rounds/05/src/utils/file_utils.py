"""File helper utilities: reading employee lists and writing result files."""

import os
from datetime import datetime
from typing import Optional

RESULT_FILE_PREFIX = "LotteryResults"


class FileUtils:
    """Reads text files with common encodings and writes TXT result files."""

    ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def read_lines(self, path: str) -> list[str]:
        """Return the lines of a text file, decoding with a suitable encoding.

        Raises ValueError if no supported encoding can decode the file.
        """
        with open(path, "rb") as handle:
            raw = handle.read()
        for encoding in self.ENCODINGS:
            try:
                text = raw.decode(encoding)
                return text.splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("unable to decode the file (unsupported encoding)")

    def write_text(self, path: str, content: str) -> str:
        """Write text content as UTF-8 and return the absolute file path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_result_file_name(self, when: Optional[datetime] = None) -> str:
        """Return a name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return f"{RESULT_FILE_PREFIX}_{when.strftime('%Y%m%d_%H%M%S')}.txt"

    def unique_path(self, directory: str, file_name: str) -> str:
        """Return a path inside directory that does not overwrite an existing file."""
        base, ext = os.path.splitext(file_name)
        path = os.path.join(directory, file_name)
        counter = 1
        while os.path.exists(path):
            path = os.path.join(directory, f"{base}_{counter}{ext}")
            counter += 1
        return path

    def save_result_file(self, content: str, directory: str = ".",
                         when: Optional[datetime] = None) -> str:
        """Save content as a timestamped result TXT file and return its path."""
        file_name = self.build_result_file_name(when)
        path = self.unique_path(directory, file_name)
        return self.write_text(path, content)
