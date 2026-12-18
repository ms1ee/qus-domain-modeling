import re
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils

HEADER_KEYWORDS = {"name", "姓名"}
INT_PATTERN = re.compile(r"^[+-]?\d+$")
NON_NEGATIVE_INT_PATTERN = re.compile(r"^\d+$")
FIELD_SPLIT_PATTERN = re.compile(r"[,\t，]")


class ImportFormatError(Exception):
    """Raised when the employee list file is missing fields or malformed."""


class EmployeeManager:
    """Imports, summarizes and queries the employee list."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []
        self._source_file = None
        self._imported_at = None

    # ------------------------------------------------------------------ #
    # Properties
    # ------------------------------------------------------------------ #
    @property
    def employees(self):
        """Return a shallow copy of the employee list."""
        return [dict(e) for e in self._employees]

    @property
    def source_file(self):
        return self._source_file

    @property
    def imported_at(self):
        return self._imported_at

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path):
        """Import the employee list from a CSV/text file and return a summary dict."""
        text = self._file_utils.read_text(path)
        employees = self.parse_text(text)
        if not employees:
            raise ImportFormatError("文件中没有有效的员工记录。")
        self._employees = employees
        self._source_file = path
        self._imported_at = datetime.now()
        return self.build_summary()

    def parse_text(self, text):
        """Parse raw text into a list of employee dicts."""
        employees = []
        first_line = True
        for line_no, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip().lstrip("\ufeff")
            if not line:
                continue
            fields = self._split_line(line)
            if first_line:
                first_line = False
                if self._is_header(fields):
                    continue

            if len(fields) < 4:
                raise ImportFormatError(
                    f"第{line_no}行格式错误：需要包含姓名、员工编号、参与积分、"
                    f"司龄（月）四个字段，当前仅有 {len(fields)} 个字段。"
                )
            if len(fields) > 4:
                raise ImportFormatError(
                    f"第{line_no}行格式错误：字段过多，应为4个字段，当前为 {len(fields)} 个。"
                )

            name, employee_id, points_text, tenure_text = fields
            if not name:
                raise ImportFormatError(f"第{line_no}行缺少字段：姓名。")
            if not employee_id:
                raise ImportFormatError(f"第{line_no}行缺少字段：员工编号。")
            if not points_text:
                raise ImportFormatError(f"第{line_no}行缺少字段：参与积分。")
            if not tenure_text:
                raise ImportFormatError(f"第{line_no}行缺少字段：司龄（月）。")
            if not INT_PATTERN.match(points_text):
                raise ImportFormatError(
                    f"第{line_no}行格式错误：参与积分必须为整数，当前为“{points_text}”。"
                )
            if not NON_NEGATIVE_INT_PATTERN.match(tenure_text):
                raise ImportFormatError(
                    f"第{line_no}行格式错误：司龄（月）必须为非负整数，当前为“{tenure_text}”。"
                )

            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": int(points_text),
                    "tenure": int(tenure_text),
                }
            )
        return employees

    @staticmethod
    def _split_line(line):
        if "," in line or "\t" in line or "，" in line:
            return [part.strip() for part in FIELD_SPLIT_PATTERN.split(line)]
        return line.split()

    @staticmethod
    def _is_header(fields):
        return bool(fields) and fields[0].strip().lower() in HEADER_KEYWORDS

    # ------------------------------------------------------------------ #
    # Summary / preview / query
    # ------------------------------------------------------------------ #
    @staticmethod
    def department_of(employee):
        return employee["employee_id"][:2]

    def build_summary(self):
        employees = self._employees
        total = len(employees)
        if total == 0:
            return {
                "total": 0,
                "departments": [],
                "max_points": 0,
                "min_points": 0,
                "avg_points": 0.0,
                "source_file": self._source_file,
                "imported_at": self._imported_at,
            }
        counts = Counter(self.department_of(e) for e in employees)
        departments = [
            {
                "code": code,
                "headcount": counts[code],
                "ratio": counts[code] / total,
            }
            for code in sorted(counts)
        ]
        points = [e["score"] for e in employees]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(points),
            "min_points": min(points),
            "avg_points": sum(points) / total,
            "source_file": self._source_file,
            "imported_at": self._imported_at,
        }

    def preview(self, descending=False, size=10):
        """Return the top `size` records sorted by length of employment."""
        ordered = sorted(
            self._employees, key=lambda e: e["tenure"], reverse=descending
        )
        return [dict(e) for e in ordered[:size]]

    def query(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for emp in self._employees:
            if emp["employee_id"] == target:
                return dict(emp)
        return None
