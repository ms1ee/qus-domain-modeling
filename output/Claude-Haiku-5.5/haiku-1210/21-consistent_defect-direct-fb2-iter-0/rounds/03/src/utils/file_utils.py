import os


class FileUtils:
    """Helper functions for reading, writing and naming files."""

    RESULT_PREFIX = "LotteryResults"
    ENCODING = "utf-8"

    def read_text(self, path):
        with open(path, "r", encoding="utf-8-sig") as handle:
            return handle.read()

    def write_text(self, path, content):
        parent = os.path.dirname(os.path.abspath(path))
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding=self.ENCODING) as handle:
            handle.write(content)
        return path

    def exists(self, path):
        return os.path.exists(path)

    def build_result_filename(self, when):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        return f"{self.RESULT_PREFIX}_{when.strftime('%Y%m%d_%H%M%S')}.txt"
