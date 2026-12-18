import datetime
import os


class FileUtils:
    """File reading, writing and timestamped file naming helpers."""

    OUTPUT_DIR = "output"
    READ_ENCODINGS = ("utf-8-sig", "gbk", "utf-8")

    def __init__(self):
        self.output_dir = self.OUTPUT_DIR

    def read_lines(self, path):
        last_error = None
        for encoding in self.READ_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as f:
                    return f.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"unsupported file encoding ({last_error})")

    def write_text(self, path, content):
        """Writes content as UTF-8 text. Returns the absolute path written."""
        abs_path = os.path.abspath(path)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, "w", encoding="utf-8") as f:
            f.write(content)
        return abs_path

    def timestamped_filename(self, prefix):
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{prefix}_{timestamp}.txt"

    def build_output_path(self, prefix):
        """Returns a unique timestamped path inside the output directory."""
        base = self.timestamped_filename(prefix)
        path = os.path.join(self.output_dir, base)
        counter = 1
        while os.path.exists(path):
            stem = base[:-4]
            path = os.path.join(self.output_dir, f"{stem}_{counter}.txt")
            counter += 1
        return path

    def file_exists(self, path):
        return os.path.isfile(path)
