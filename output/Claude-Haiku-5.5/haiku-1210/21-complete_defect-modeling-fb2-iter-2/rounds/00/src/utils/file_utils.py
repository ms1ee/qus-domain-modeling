"""File access helpers: reading employee lists and writing TXT output files."""

import os
from datetime import datetime


class FileUtils:
    """Reads and writes text files used by the lottery system."""

    DEFAULT_OUTPUT_DIR_NAME = "lottery_results"
    READ_ENCODINGS = ("utf-8-sig", "gbk")
    WRITE_ENCODING = "utf-8-sig"

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.path.join(os.getcwd(), self.DEFAULT_OUTPUT_DIR_NAME)

    def read_text_lines(self, file_path):
        """Read a text file and return its lines, trying several encodings.

        Raises OSError if the file cannot be opened and UnicodeDecodeError if
        none of the supported encodings can decode the content.
        """
        with open(file_path, "rb") as handle:
            data = handle.read()
        for encoding in self.READ_ENCODINGS:
            try:
                return data.decode(encoding).splitlines()
            except UnicodeDecodeError:
                continue
        raise UnicodeDecodeError(
            "unknown", data, 0, 1, "unable to decode file with supported encodings"
        )

    def ensure_directory(self, directory):
        """Create the directory (and parents) if it does not exist."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def write_text_file(self, file_path, content):
        """Write text content to the given file path, creating folders as needed."""
        directory = os.path.dirname(os.path.abspath(file_path))
        self.ensure_directory(directory)
        with open(file_path, "w", encoding=self.WRITE_ENCODING, newline="\n") as handle:
            handle.write(content)
        return file_path

    def build_timestamped_path(self, prefix, extension="txt"):
        """Return a unique file path inside the output directory."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.path.join(self.output_dir, f"{prefix}_{timestamp}")
        candidate = f"{base}.{extension}"
        counter = 1
        while os.path.exists(candidate):
            candidate = f"{base}_{counter}.{extension}"
            counter += 1
        return candidate
