"""Employee list import, validation, summary statistics and query."""

import os
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from utils.file_utils import FileUtils


FIELD_SEPARATOR = re.compile(r"[,，;\t]")
HEADER_NAMES = {"name", "姓名"}


class EmployeeImportError(Exception):
    """Raised when an employee file cannot be imported (message is in Chinese)."""


def department_of(employee_id):
    """Department code is parsed from the first 2 digits of the employee ID."""
    return employee_id[:2]


@dataclass
class SummaryStatistics:
    total_count: int
    max_points: int
    min_points: int
    average_points: float
    department_headcount_ratios: dict = field(default_factory=dict)


class EmployeeListManager:
    """Imports and manages the employee list."""

    PREVIEW_LIMIT = 10

    def __init__(self):
        self._file_utils = FileUtils()
        self.employees = []
        self.source_file = None
        self.imported_at = None

    @property
    def total_count(self):
        return len(self.employees)

    def import_file(self, path):
        """Import employees from a CSV/text file. Returns the number imported.

        Records are: name, employee ID, participation points (int), length of employment in months (int).
        On any error an EmployeeImportError with a Chinese message is raised and the
        currently loaded list is left unchanged.
        """
        path = (path or "").strip().strip('"').strip("'")
        if not path or not self._file_utils.file_exists(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            lines = self._file_utils.read_text_lines(path)
        except OSError as error:
            raise EmployeeImportError(f"无法读取文件：{error}") from error

        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw text lines into employee dictionaries."""
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            fields = [item.strip() for item in FIELD_SEPARATOR.split(line)]

            if first_record:
                first_record = False
                if fields and fields[0].lower() in HEADER_NAMES:
                    continue

            if len(fields) < 4 or any(item == "" for item in fields[:4]):
                raise EmployeeImportError(
                    f"第{line_no}行数据缺失：每条记录必须包含姓名、员工编号、参与积分和工龄（月）四个字段。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段数量超过4个，应为姓名、员工编号、参与积分、工龄（月）。"
                )

            name, employee_id, points_text, tenure_text = fields
            if len(employee_id) < 2:
                raise EmployeeImportError(f"第{line_no}行格式错误：员工编号“{employee_id}”长度不足。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行错误：员工编号“{employee_id}”重复。")

            points = self._parse_non_negative_int(points_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "工龄（月）", line_no)

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _parse_non_negative_int(text, label, line_no):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：{label}必须为整数，实际为“{text}”。"
            ) from None
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行错误：{label}不能为负数。")
        return value

    def summary_statistics(self):
        """Compute total count, points max/min/average and department headcount ratios."""
        if not self.employees:
            raise ValueError("No employees loaded.")
        total = len(self.employees)
        points = [employee["score"] for employee in self.employees]
        counts = Counter(department_of(employee["employee_id"]) for employee in self.employees)
        ratios = {dept: count / total for dept, count in sorted(counts.items())}
        return SummaryStatistics(
            total_count=total,
            max_points=max(points),
            min_points=min(points),
            average_points=sum(points) / total,
            department_headcount_ratios=ratios,
        )

    def preview(self, ascending=False):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda employee: employee["tenure"], reverse=not ascending)
        return ordered[:self.PREVIEW_LIMIT]

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        key = (employee_id or "").strip()
        for employee in self.employees:
            if employee["employee_id"] == key:
                return employee
        return None
