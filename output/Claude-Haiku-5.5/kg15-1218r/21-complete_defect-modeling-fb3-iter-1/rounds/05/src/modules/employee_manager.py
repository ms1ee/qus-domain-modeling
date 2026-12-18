"""Employee list import, statistics, preview and query."""

import re
from collections import Counter
from datetime import datetime

from modules.models import Employee
from utils.file_utils import FileUtils

PREVIEW_SIZE = 10
FIELD_COUNT = 4
_SPLIT_PATTERN = re.compile(r"[,，;；\t]")
_INT_PATTERN = re.compile(r"\d+")
_DIGITS = "0123456789"
HEADER_KEYWORDS = {
    "name", "姓名",
    "employee id", "employee_id", "employeeid", "员工编号", "工号",
    "participation points", "points", "积分", "参与积分",
    "length of employment", "tenure", "工龄", "工龄（月）", "工龄(月)",
}


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self):
        self.employees: list[Employee] = []
        self.source_file_path: str | None = None
        self.imported_at: datetime | None = None
        self._file_utils = FileUtils()

    # ----- Import -----------------------------------------------------------
    def import_file(self, path: str) -> int:
        """Import employees from a CSV/TXT file. Returns the number imported.

        Raises FileNotFoundError, OSError or ValueError (Chinese message) on failure.
        Nothing is replaced if the import fails.
        """
        lines = self._file_utils.read_text_lines(path)
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file_path = path
        self.imported_at = datetime.now()
        return len(employees)

    def parse_lines(self, lines: list[str]) -> list[Employee]:
        """Parse raw lines into Employee objects, validating every field."""
        employees: list[Employee] = []
        seen_ids: set[str] = set()
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            text = raw.replace("\ufeff", "").strip()
            if not text:
                continue
            fields = self._split_fields(text)
            if first_record:
                first_record = False
                if self._is_header(fields):
                    continue
            if len(fields) != FIELD_COUNT or any(f == "" for f in fields):
                raise ValueError(
                    f"第{line_no}行格式错误：必须包含姓名、员工编号、参与积分、工龄（月）四个非空字段。"
                )
            name, employee_id, points_text, tenure_text = fields
            if len(employee_id) < 2 or not all(c in _DIGITS for c in employee_id[:2]):
                raise ValueError(f"第{line_no}行员工编号格式错误：前两位必须为数字部门代码。")
            points = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄（月）")
            if employee_id in seen_ids:
                raise ValueError(f"第{line_no}行员工编号重复：{employee_id}。")
            seen_ids.add(employee_id)
            employees.append(Employee(name, employee_id, points, tenure))
        if not employees:
            raise ValueError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(text: str) -> list[str]:
        parts = [part.strip() for part in _SPLIT_PATTERN.split(text)]
        if len(parts) == 1:
            parts = text.split()
        return parts

    @staticmethod
    def _is_header(fields: list[str]) -> bool:
        return any(field.strip().lower() in HEADER_KEYWORDS for field in fields)

    @staticmethod
    def _parse_non_negative_int(text: str, line_no: int, label: str) -> int:
        value = text.strip()
        if not _INT_PATTERN.fullmatch(value):
            raise ValueError(f"第{line_no}行{label}格式错误：必须为非负整数。")
        return int(value)

    # ----- Statistics -------------------------------------------------------
    def get_statistics(self) -> dict:
        """Return total count, department ratios and points distribution."""
        total = len(self.employees)
        if total == 0:
            return {"total": 0, "departments": [], "points": None}
        counts = Counter(emp.department for emp in self.employees)
        departments = [
            (code, count, count / total) for code, count in sorted(counts.items())
        ]
        points = [emp.participation_points for emp in self.employees]
        return {
            "total": total,
            "departments": departments,
            "points": {
                "max": max(points),
                "min": min(points),
                "avg": sum(points) / total,
            },
        }

    def format_statistics(self) -> str:
        """Human readable summary statistics."""
        stats = self.get_statistics()
        if stats["total"] == 0:
            return "No employee data loaded."
        lines = [
            f"Total employees: {stats['total']}",
            "Department headcount ratios:",
        ]
        for code, count, ratio in stats["departments"]:
            lines.append(f"  Dept {code}: {count} ({ratio * 100:.2f}%)")
        points = stats["points"]
        lines.extend([
            "Participation points distribution:",
            f"  Maximum: {points['max']}",
            f"  Minimum: {points['min']}",
            f"  Average: {points['avg']:.2f}",
        ])
        return "\n".join(lines)

    # ----- Preview and query -----------------------------------------------
    def preview(self, order: str = "desc") -> list[Employee]:
        """Return up to 10 employees sorted by length of employment."""
        if order not in ("asc", "desc"):
            raise ValueError("排序方式必须为 asc 或 desc。")
        ordered = sorted(
            self.employees,
            key=lambda emp: emp.length_of_employment,
            reverse=(order == "desc"),
        )
        return ordered[:PREVIEW_SIZE]

    def find_by_id(self, employee_id: str) -> Employee | None:
        """Exact match lookup by employee ID."""
        target = employee_id.strip()
        for emp in self.employees:
            if emp.employee_id == target:
                return emp
        return None
