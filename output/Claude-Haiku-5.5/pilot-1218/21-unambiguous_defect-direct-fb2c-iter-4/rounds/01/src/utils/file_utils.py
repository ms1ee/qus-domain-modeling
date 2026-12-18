"""File access helpers."""
import datetime
import os


class FileUtils:
    """Reads and writes text files used by the lottery system."""

    DEFAULT_OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk")

    def read_lines(self, path):
        """Read a text file and return its lines.

        Raises OSError if the file cannot be opened or decoded.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"file not found: {path}")
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise OSError(f"unable to decode file (supported: UTF-8, GBK): {path}")

    def write_text(self, path, content):
        """Write text content to the given path, creating directories as needed."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def build_timestamped_path(self, prefix, directory=None, extension=".txt"):
        """Return a unique timestamped file path such as lottery_report_20240101_120000.txt."""
        directory = directory or self.DEFAULT_OUTPUT_DIR
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"{prefix}_{timestamp}"
        path = os.path.join(directory, base + extension)
        counter = 1
        while os.path.exists(path):
            path = os.path.join(directory, f"{base}_{counter}{extension}")
            counter += 1
        return path
