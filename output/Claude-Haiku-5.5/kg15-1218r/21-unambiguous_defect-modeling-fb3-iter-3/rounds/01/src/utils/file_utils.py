"""File system helpers: reading lists, writing TXT exports, timestamped names."""

import datetime
import os
import time


class FileUtils:
    """Generic file operations used by the lottery system."""

    OUTPUT_DIR_NAME = "output"

    def __init__(self):
        self.output_dir = os.path.abspath(os.path.join(os.getcwd(), self.OUTPUT_DIR_NAME))

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with BOM support) first and GBK as fallback."""
        last_error = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as error:
                last_error = error
        raise ValueError(f"Unsupported file encoding: {last_error}")

    def ensure_dir(self, directory):
        os.makedirs(directory, exist_ok=True)

    def write_text(self, path, content):
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_dir(directory)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    @staticmethod
    def timestamp_filename(prefix, extension="txt", now=None):
        """Filename in the form <prefix>_YYYYMMDD_HHMMSS.<extension>."""
        moment = now or datetime.datetime.now()
        return f"{prefix}_{moment.strftime('%Y%m%d_%H%M%S')}.{extension}"

    def build_output_path(self, prefix, extension="txt", now=None):
        """Return a unique timestamped path inside the output directory.

        The name keeps the strict format <prefix>_YYYYMMDD_HHMMSS.<extension>.
        If a file with that name already exists, the method waits for the clock
        to move on to the next second instead of adding a suffix.
        """
        self.ensure_dir(self.output_dir)
        moment = now or datetime.datetime.now()
        while True:
            path = os.path.join(self.output_dir, self.timestamp_filename(prefix, extension, moment))
            if not os.path.exists(path):
                return path
            time.sleep(0.2)
            moment = datetime.datetime.now()
