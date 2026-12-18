"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils

HEADER_NAMES = {"name", "姓名"}
FIELD_SEPARATOR = re.compile(r"[,\t，]")
DEPARTMENT_PATTERN = re.compile(r"[0-9]{2}")
INTEGER_PATTERN = re.compile(r"[+-]?[0-9]+")
PREVIEW_SIZE = 10


class EmployeeImportError(Exception):
    """Raised when the employee file misses fields or has an invalid format."""


class EmployeeManager:
    """Holds the employee list and provides statistics and queries.

    Each employee is a dict with keys:
      "name", "employee_id", "score" (participation points, int),
      "tenure" (length of employment in months, int).
    """

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    @property
    def employees(self):
        """Return a shallow copy of the employee list."""
        return list(self._employees)

    def has_data(self):
        return bool(self._employees)

    # ------------------------------------------------------------ import
    def import_file(self, path):
        """Import the list from a CSV/TXT file. Returns the number of records.

        The import is terminated with EmployeeImportError on the first
        problem; previously loaded data is kept in that case.
        """
        lines = self._file_utils.read_text_lines(path)
        employees = self.parse_lines(lines)
        self._employees = employees
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw lines: name, employee ID, participation points, tenure."""
        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = [field.strip() for field in FIELD_SEPARATOR.split(line)]
            is_first = first_record
            first_record = False
            if is_first and fields and fields[0].lower() in HEADER_NAMES:
                continue  # optional header line

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第 {line_no} 行格式错误：每行应包含 姓名、工号、参与积分、在职月数 "
                    f"共 4 个字段，实际为 {len(fields)} 个字段。"
                )
            name, employee_id, score_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第 {line_no} 行：姓名不能为空。")
            if not employee_id:
                raise EmployeeImportError(f"第 {line_no} 行：工号不能为空。")
            if not DEPARTMENT_PATTERN.fullmatch(employee_id[:2]):
                raise EmployeeImportError(
                    f"第 {line_no} 行：工号 {employee_id} 格式错误，工号前两位必须为数字部门编码。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第 {line_no} 行：工号 {employee_id} 重复。")
            seen_ids.add(employee_id)

            score = self._parse_non_negative_int(score_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "在职月数")
            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": score,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise EmployeeImportError("名单为空，未导入任何记录。")
        return employees

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_name):
        if not INTEGER_PATTERN.fullmatch(text):
            raise EmployeeImportError(
                f"第 {line_no} 行：{field_name} 必须为整数，当前值为“{text}”。"
            )
        value = int(text)
        if value < 0:
            raise EmployeeImportError(f"第 {line_no} 行：{field_name} 不能为负数。")
        return value

    # ------------------------------------------------------------ statistics
    def statistics(self):
        """Return total count, department ratios and points distribution."""
        total = len(self._employees)
        if total == 0:
            return {"total": 0, "departments": {}, "score": None}

        counts = Counter(emp["employee_id"][:2] for emp in self._employees)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        scores = [emp["score"] for emp in self._employees]
        score = {
            "max": max(scores),
            "min": min(scores),
            "avg": sum(scores) / total,
        }
        return {"total": total, "departments": departments, "score": score}

    # ------------------------------------------------------------ preview / query
    def preview(self, order="asc"):
        """Return the top 10 records sorted by length of employment."""
        reverse = order == "desc"
        ordered = sorted(self._employees, key=lambda emp: emp["tenure"], reverse=reverse)
        return [dict(emp) for emp in ordered[:PREVIEW_SIZE]]

    def query(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for emp in self._employees:
            if emp["employee_id"] == target:
                return dict(emp)
        return None
