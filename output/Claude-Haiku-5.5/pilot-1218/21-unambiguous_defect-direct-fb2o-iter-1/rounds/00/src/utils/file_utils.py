"""File helper utilities: reading employee files and writing TXT outputs."""

import datetime
import os


class FileUtils:
    """Provides file reading and writing helpers."""

    def __init__(self, output_dir="lottery_output"):
        self.output_dir = output_dir

    def read_text_lines(self, path):
        """Read a text/CSV file and return its lines.

        Tries UTF-8 (with optional BOM) first, then falls back to GBK.
        Raises FileNotFoundError / OSError if the file cannot be read.
        """
        last_error = None
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise OSError(f"无法解析文件编码：{path}") from last_error

    def ensure_output_dir(self):
        """Create the output directory if it does not exist."""
        os.makedirs(self.output_dir, exist_ok=True)
        return self.output_dir

    def build_timestamped_name(self, prefix, now=None, ext=".txt"):
        """Build a file name such as lottery_report_20240101_120000.txt."""
        if now is None:
            now = datetime.datetime.now()
        return f"{prefix}_{now.strftime('%Y%m%d_%H%M%S')}{ext}"

    def write_text(self, path, content):
        """Write text content to the given path using UTF-8."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def save_timestamped_text(self, prefix, content):
        """Save content to a unique timestamped TXT file and return its absolute path."""
        self.ensure_output_dir()
        base_name = self.build_timestamped_name(prefix)
        path = os.path.join(self.output_dir, base_name)
        counter = 1
        while os.path.exists(path):
            stem = base_name[: -len(".txt")]
            path = os.path.join(self.output_dir, f"{stem}_{counter}.txt")
            counter += 1
        return self.write_text(path, content)
