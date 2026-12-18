"""File system helpers: reading lists, writing TXT exports, timestamped names."""

import datetime
import os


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
        moment = now or datetime.datetime.now()
        return f"{prefix}_{moment.strftime('%Y%m%d_%H%M%S')}.{extension}"

    def build_output_path(self, prefix, extension="txt", now=None):
        """Return a unique timestamped path inside the output directory."""
        self.ensure_dir(self.output_dir)
        name = self.timestamp_filename(prefix, extension, now)
        path = os.path.join(self.output_dir, name)
        counter = 1
        while os.path.exists(path):
            stem = name[: -(len(extension) + 1)]
            path = os.path.join(self.output_dir, f"{stem}_{counter}.{extension}")
            counter += 1
        return path
