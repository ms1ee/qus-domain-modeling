"""File helpers: encoding-tolerant reading, writing, and timestamped output paths."""

import datetime
import os
import time


class FileUtils:
    """Provides file read/write helpers and timestamped output file naming."""

    # Encodings tried in order when reading user-supplied files.
    ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    # Project root is two levels above src/utils/.
    OUTPUT_DIR = os.path.abspath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "output")
    )

    def read_text_file(self, path):
        """Read a text file, trying several common encodings.

        Raises FileNotFoundError if the file does not exist and ValueError if
        the encoding cannot be determined.
        """
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码保存文件。")

    def write_text_file(self, path, content):
        """Write text to a file in UTF-8, creating parent directories if needed."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def generate_timestamped_filename(self, prefix, extension="txt", when=None):
        """Build a file name such as LotteryResults_20240101_120000.txt."""
        when = when or datetime.datetime.now()
        stamp = when.strftime("%Y%m%d_%H%M%S")
        return f"{prefix}_{stamp}.{extension}"

    def create_output_path(self, prefix, extension="txt"):
        """Return a unique timestamped path inside the output directory.

        The file name always keeps the PREFIX_YYYYMMDD_HHMMSS.ext format. If the
        file already exists, the method waits for the next second so that the
        timestamp changes instead of appending a suffix.
        """
        os.makedirs(self.OUTPUT_DIR, exist_ok=True)
        when = datetime.datetime.now()
        path = os.path.join(
            self.OUTPUT_DIR, self.generate_timestamped_filename(prefix, extension, when)
        )
        while os.path.exists(path):
            time.sleep(1.0)
            when = datetime.datetime.now()
            path = os.path.join(
                self.OUTPUT_DIR, self.generate_timestamped_filename(prefix, extension, when)
            )
        return path
