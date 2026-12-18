"""File handling helpers: employee list import, text output and file naming."""

import os
import re
from datetime import datetime


class DataFormatError(ValueError):
    """Raised when an employee list cannot be imported."""


INT_PATTERN = re.compile(r"[+-]?\d+")
# ASCII comma, tab, semicolon, full-width comma and full-width semicolon.
FIELD_SPLIT = re.compile(r"[,\t;\uff0c\uff1b]")
HEADER_NAMES = {"name", "\u59d3\u540d"}


class FileUtils:
    """Provides file reading, parsing and writing utilities."""

    OUTPUT_DIR = "output"

    def read_text(self, path):
        """Read a text file trying UTF-8 (with BOM support) first, then GBK."""
        with open(path, "rb") as handle:
            raw = handle.read()
        for encoding in ("utf-8-sig", "gbk"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise DataFormatError("\u6587\u4ef6\u7f16\u7801\u65e0\u6cd5\u8bc6\u522b\uff0c\u8bf7\u4f7f\u7528UTF-8\u6216GBK\u7f16\u7801\u3002")

    def load_employee_file(self, path):
        """Parse an employee CSV/text file.

        Each record must contain: name, employee ID, participation points (int),
        length of employment in months (int). Returns a list of dicts with keys
        "name", "employee_id", "score", "tenure". Raises DataFormatError with a
        Chinese message on any problem.
        """
        if not os.path.isfile(path):
            raise DataFormatError(f"\u6587\u4ef6\u4e0d\u5b58\u5728\uff1a{path}")

        text = self.read_text(path)
        employees = []
        seen_ids = set()
        first_content_line = True

        for lineno, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue

            fields = [field.strip() for field in FIELD_SPLIT.split(line)]

            if first_content_line:
                first_content_line = False
                if fields[0].lower() in HEADER_NAMES:
                    continue  # optional header row

            if len(fields) < 4:
                raise DataFormatError(
                    f"\u7b2c{lineno}\u884c\u7f3a\u5c11\u5b57\u6bb5\uff1a\u9700\u8981\u201c\u59d3\u540d\u3001\u5de5\u53f7\u3001\u53c2\u4e0e\u79ef\u5206\u3001\u5de5\u9f84\uff08\u6708\uff09\u201d\u56db\u9879\uff0c"
                    f"\u5b9e\u9645\u4ec5\u6709{len(fields)}\u9879\u3002"
                )
            if len(fields) > 4:
                raise DataFormatError(
                    f"\u7b2c{lineno}\u884c\u683c\u5f0f\u9519\u8bef\uff1a\u5b57\u6bb5\u6570\u91cf\u4e3a{len(fields)}\uff0c\u5e94\u4e3a4\u4e2a\u5b57\u6bb5\u3002"
                )

            name, employee_id, score_text, tenure_text = fields

            if not name:
                raise DataFormatError(f"\u7b2c{lineno}\u884c\u59d3\u540d\u4e3a\u7a7a\u3002")
            if len(employee_id) < 2 or not employee_id.isalnum():
                raise DataFormatError(
                    f"\u7b2c{lineno}\u884c\u5de5\u53f7\u65e0\u6548\uff1a\u5de5\u53f7\u81f3\u5c11\u4e3a2\u4f4d\uff0c\u4e14\u4ec5\u5305\u542b\u5b57\u6bcd\u6216\u6570\u5b57\u3002"
                )
            if employee_id in seen_ids:
                raise DataFormatError(f"\u7b2c{lineno}\u884c\u5de5\u53f7{employee_id}\u91cd\u590d\u3002")
            if not INT_PATTERN.fullmatch(score_text):
                raise DataFormatError(f"\u7b2c{lineno}\u884c\u53c2\u4e0e\u79ef\u5206\u5fc5\u987b\u4e3a\u6574\u6570\u3002")
            score = int(score_text)
            if score < 0:
                raise DataFormatError(f"\u7b2c{lineno}\u884c\u53c2\u4e0e\u79ef\u5206\u4e0d\u80fd\u4e3a\u8d1f\u6570\u3002")
            if not INT_PATTERN.fullmatch(tenure_text):
                raise DataFormatError(f"\u7b2c{lineno}\u884c\u5de5\u9f84\uff08\u6708\uff09\u5fc5\u987b\u4e3a\u6574\u6570\u3002")
            tenure = int(tenure_text)
            if tenure < 0:
                raise DataFormatError(f"\u7b2c{lineno}\u884c\u5de5\u9f84\uff08\u6708\uff09\u4e0d\u80fd\u4e3a\u8d1f\u6570\u3002")

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise DataFormatError("\u6587\u4ef6\u4e2d\u6ca1\u6709\u6709\u6548\u7684\u5458\u5de5\u8bb0\u5f55\u3002")
        return employees

    def write_text(self, path, content):
        """Write text content (UTF-8) to path, creating directories as needed. Returns absolute path."""
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def make_timestamped_filename(self, prefix, when=None):
        """Return a file name such as lottery_report_20240101_120000.txt."""
        when = when or datetime.now()
        return f"{prefix}_{when:%Y%m%d_%H%M%S}.txt"

    def build_report_path(self, prefix):
        """Return a timestamped path inside the output directory."""
        return os.path.join(self.OUTPUT_DIR, self.make_timestamped_filename(prefix))
