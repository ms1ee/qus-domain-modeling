"""File helpers: reading employee lists and writing timestamped TXT files."""
import datetime
import os


class FileUtils:
    """Provides text file reading and writing helpers."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def read_text(self, path):
        """Read a text file, trying UTF-8 (with BOM support) and then GBK.

        Raises FileNotFoundError if the file does not exist and ValueError if
        the encoding cannot be recognized.
        """
        with open(path, "rb") as fh:
            raw = fh.read()
        for encoding in self.ENCODINGS:
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码（请使用 UTF-8 或 GBK 编码）")

    def ensure_directory(self, directory):
        """Create the directory (and parents) if it does not exist."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path, content):
        """Write text content to path using UTF-8; returns the absolute path."""
        abs_path = os.path.abspath(path)
        self.ensure_directory(os.path.dirname(abs_path))
        with open(abs_path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return abs_path

    def build_timestamped_name(self, prefix, extension=".txt", moment=None):
        """Build a file name such as lottery_report_20240101_120000.txt."""
        moment = moment or datetime.datetime.now()
        return "{}_{}{}".format(prefix, moment.strftime("%Y%m%d_%H%M%S"), extension)

    def save_timestamped(self, directory, prefix, content):
        """Save content into a timestamped TXT file inside directory.

        Returns the absolute path of the saved file.
        """
        file_name = self.build_timestamped_name(prefix)
        return self.write_text(os.path.join(directory, file_name), content)
