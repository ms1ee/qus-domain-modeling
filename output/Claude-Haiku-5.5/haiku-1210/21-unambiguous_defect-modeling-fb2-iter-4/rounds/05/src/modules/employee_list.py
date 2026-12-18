"""Employee list management: import, statistics, preview and query."""

import re
from collections import Counter
from datetime import datetime

from modules.statistical_tests import mean
from utils.file_utils import FileUtils

DEPARTMENT_CODE_LENGTH = 2
PREVIEW_SIZE = 10
VALID_ORDERS = ("asc", "desc")
FIELD_SPLIT_PATTERN = re.compile(r"[,\t;]")
FIELD_COUNT = 4
HEADER_HINTS = ("point", "tenure", "month", "积分", "工龄", "月")


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported (message is in Chinese)."""


def department_of(employee_id):
    """Department code is taken from the first two characters of the employee ID."""
    return employee_id[:DEPARTMENT_CODE_LENGTH]


def _is_integer(text):
    try:
        int(text)
        return True
    except ValueError:
        return False


class EmployeeList:
    """Holds the imported employee records.

    Each employee is a dict with keys: name, employee_id, score, tenure.
    """

    def __init__(self):
        self._employees = []
        self.source_file = None
        self.imported_at = None
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import a CSV/text employee file. Returns the number of imported employees.

        Columns (comma, tab or semicolon separated): name, employee ID,
        participation points (integer), length of employment in months (integer).
        A header line is skipped automatically. Any error terminates the import
        with a Chinese error message via EmployeeImportError; the previous list is kept.
        """
        try:
            text = self._file_utils.read_text(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}")
        except (OSError, UnicodeDecodeError):
            raise EmployeeImportError(f"无法读取文件：{path}")

        lines = [line for line in text.splitlines() if line.strip()]
        if not lines:
            raise EmployeeImportError("文件为空，未导入任何员工记录。")

        start = 1 if self._is_header(lines[0]) else 0
        employees = []
        seen_ids = set()
        for line_no, line in enumerate(lines[start:], start=start + 1):
            employee = self._parse_line(line, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{employee['employee_id']}")
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")

        self._employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return len(employees)

    def _split_fields(self, line):
        return [field.strip() for field in FIELD_SPLIT_PATTERN.split(line)]

    def _is_header(self, line):
        fields = self._split_fields(line)
        if len(fields) != FIELD_COUNT:
            return False
        if _is_integer(fields[2]):
            return False
        hint_text = (fields[2] + fields[3]).lower()
        return any(hint in hint_text for hint in HEADER_HINTS)

    def _parse_line(self, line, line_no):
        fields = self._split_fields(line)
        if len(fields) != FIELD_COUNT:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：应包含{FIELD_COUNT}个字段（姓名、工号、参与积分、工龄月数），"
                f"当前为{len(fields)}个字段。"
            )
        name, employee_id, score_text, tenure_text = fields
        if not all(fields):
            raise EmployeeImportError(f"第{line_no}行存在缺失字段，请补全姓名、工号、参与积分和工龄。")
        if (len(employee_id) < DEPARTMENT_CODE_LENGTH
                or not employee_id[:DEPARTMENT_CODE_LENGTH].isdigit()):
            raise EmployeeImportError(
                f"第{line_no}行工号格式错误：工号前两位必须为数字（用于识别部门），当前为“{employee_id}”。"
            )
        score = self._parse_non_negative_int(score_text, "参与积分", line_no)
        tenure = self._parse_non_negative_int(tenure_text, "工龄（月）", line_no)
        return {"name": name, "employee_id": employee_id, "score": score, "tenure": tenure}

    def _parse_non_negative_int(self, text, label, line_no):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行{label}必须为整数，当前值为“{text}”。")
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行{label}必须为非负整数，当前值为“{text}”。")
        return value

    # -------------------------------------------------------------- accessors
    def is_empty(self):
        return not self._employees

    def get_employees(self):
        """Return a shallow copy of the employee list."""
        return list(self._employees)

    # ------------------------------------------------------------- statistics
    def statistics(self):
        total = len(self._employees)
        if total == 0:
            return {"total": 0, "departments": {}, "max_points": 0,
                    "min_points": 0, "mean_points": 0.0}
        counts = Counter(department_of(e["employee_id"]) for e in self._employees)
        departments = {
            code: {"headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(scores),
            "min_points": min(scores),
            "mean_points": mean(scores),
        }

    def format_statistics(self):
        if self.is_empty():
            return "No employee data loaded."
        stats = self.statistics()
        lines = [
            "=== Employee List Summary ===",
            f"Source file: {self.source_file}",
            f"Imported at: {self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {stats['total']}",
            "Department headcount ratios:",
        ]
        for code, info in stats["departments"].items():
            lines.append(f"  Dept {code}: {info['headcount']} ({info['ratio']:.2%})")
        lines.append(
            f"Participation points - max: {stats['max_points']}, "
            f"min: {stats['min_points']}, mean: {stats['mean_points']:.2f}"
        )
        return "\n".join(lines)

    # ---------------------------------------------------------------- preview
    def preview(self, order="asc"):
        """Return up to 10 employees sorted by length of employment."""
        if order not in VALID_ORDERS:
            raise ValueError("排序方式必须为 asc 或 desc。")
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ordered[:PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Return the employee with the given ID, or None."""
        target = employee_id.strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
