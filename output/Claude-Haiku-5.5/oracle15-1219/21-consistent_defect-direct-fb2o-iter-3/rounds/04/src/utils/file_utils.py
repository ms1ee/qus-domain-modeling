"""File and formatting helpers."""

import os
from datetime import datetime


class FileUtils:
    """Reads employee lists and writes result files."""

    ENCODINGS = ("utf-8-sig", "gbk")

    def read_text_lines(self, path):
        """Read text lines trying UTF-8 (with BOM support) then GBK."""
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
        raise OSError(f"unsupported file encoding: {last_error}")

    @staticmethod
    def build_result_filename(now=None):
        current = now or datetime.now()
        return f"LotteryResults_{current:%Y%m%d_%H%M%S}.txt"

    def save_text(self, content, filename, directory=None):
        """Write content to a file and return its absolute path."""
        target_dir = directory or os.getcwd()
        path = os.path.join(target_dir, filename)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    @staticmethod
    def format_table(headers, rows):
        """Return a simple left-aligned text table."""
        str_rows = [[str(cell) for cell in row] for row in rows]
        widths = [len(str(h)) for h in headers]
        for row in str_rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))
        def fmt(cells):
            return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells))
        separator = "  ".join("-" * w for w in widths)
        lines = [fmt([str(h) for h in headers]), separator]
        lines.extend(fmt(row) for row in str_rows)
        return "\n".join(lines)
