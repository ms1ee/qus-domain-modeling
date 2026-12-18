"""File reading and writing helpers."""
import datetime
import os


class FileUtils:
    """Handles text file reading, writing and result file naming."""

    RESULT_FILE_PREFIX = "LotteryResults_"
    RESULT_FILE_SUFFIX = ".txt"
    ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_file(self, file_path):
        """Read a text file, trying UTF-8 first and falling back to GBK.

        Raises OSError if the file cannot be opened and ValueError if the
        content cannot be decoded with any supported encoding.
        """
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(file_path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"Unable to decode file: {file_path}") from last_error

    def build_result_file_name(self, now=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        if now is None:
            now = datetime.datetime.now()
        return f"{self.RESULT_FILE_PREFIX}{now:%Y%m%d_%H%M%S}{self.RESULT_FILE_SUFFIX}"

    def write_text_file(self, file_path, content, encoding="utf-8"):
        """Write text content to a file, creating parent folders if needed.

        Returns the absolute path of the written file.
        """
        directory = os.path.dirname(os.path.abspath(file_path))
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", encoding=encoding) as handle:
            handle.write(content)
        return os.path.abspath(file_path)

    def save_result_file(self, content, directory=".", now=None):
        """Save result content into a timestamped TXT file and return its path."""
        file_name = self.build_result_file_name(now)
        file_path = os.path.join(directory, file_name)
        return self.write_text_file(file_path, content)

    def file_exists(self, file_path):
        """Return True if the given path refers to an existing file."""
        return os.path.isfile(file_path)
