"""Employee list import, statistics, preview and query."""

import csv
import os
from collections import Counter
from datetime import datetime

from modules.models import Employee
from utils.file_utils import FileUtils
from utils.formatting import format_table

HEADER_NAMES = {"name", "姓名"}
PREVIEW_HEADERS = ["No.", "Name", "Employee ID", "Dept", "Points", "Tenure (months)"]


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


class EmployeeList:
    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self.source_file_path = None
        self.imported_at = None
        self.employees = []

    def is_loaded(self) -> bool:
        return bool(self.employees)

    # ----- import --------------------------------------------------------

    def import_file(self, path):
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"错误：文件不存在：{path}")
        try:
            lines = self._file_utils.read_lines(path)
        except OSError as exc:
            raise EmployeeImportError(f"错误：无法读取文件：{exc}") from exc
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file_path = os.path.abspath(path)
        self.imported_at = datetime.now()
        return employees

    def parse_lines(self, lines):
        employees = []
        seen_ids = set()
        first_record = True
        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            delimiter = "\t" if "\t" in line else ","
            try:
                fields = [f.strip() for f in next(csv.reader([line], delimiter=delimiter))]
            except csv.Error as exc:
                raise EmployeeImportError(f"错误：第{lineno}行格式错误：{exc}") from exc

            if first_record:
                first_record = False
                if fields and fields[0].lower() in HEADER_NAMES:
                    continue  # header row

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"错误：第{lineno}行字段缺失，需要包含姓名、工号、参与积分、在职月数四个字段。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(f"错误：第{lineno}行格式错误，字段数量超过四个。")

            name, emp_id, points_text, tenure_text = fields
            if not name or not emp_id or not points_text or not tenure_text:
                raise EmployeeImportError(f"错误：第{lineno}行字段缺失，姓名、工号、参与积分、在职月数均不能为空。")
            if len(emp_id) < 2 or not (emp_id[:2].isascii() and emp_id[:2].isdigit()):
                raise EmployeeImportError(f"错误：第{lineno}行工号格式错误，工号前两位必须为数字（用于部门识别）。")
            if emp_id in seen_ids:
                raise EmployeeImportError(f"错误：第{lineno}行工号重复：{emp_id}。")

            points = self._parse_non_negative_int(points_text, lineno, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, lineno, "在职月数")

            seen_ids.add(emp_id)
            employees.append(Employee(name, emp_id, points, tenure))

        if not employees:
            raise EmployeeImportError("错误：文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _parse_non_negative_int(text, lineno, label):
        try:
            value = int(text)
        except ValueError as exc:
            raise EmployeeImportError(f"错误：第{lineno}行{label}必须为整数：{text}") from exc
        if value < 0:
            raise EmployeeImportError(f"错误：第{lineno}行{label}不能为负数：{text}")
        return value

    # ----- statistics ----------------------------------------------------

    def summary(self) -> dict:
        total = len(self.employees)
        points = [e.participation_points for e in self.employees]
        counts = Counter(e.department for e in self.employees)
        departments = [
            {"code": code, "headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        ]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(points),
            "min_points": min(points),
            "avg_points": sum(points) / total,
        }

    def format_summary(self) -> str:
        s = self.summary()
        lines = []
        if self.source_file_path:
            lines.append(f"Source file: {self.source_file_path}")
        if self.imported_at:
            lines.append(f"Imported at: {self.imported_at:%Y-%m-%d %H:%M:%S}")
        lines.append(f"Total people: {s['total']}")
        lines.append("Department headcount ratios:")
        for dept in s["departments"]:
            lines.append(f"  Dept {dept['code']}: {dept['headcount']} ({dept['ratio'] * 100:.2f}%)")
        lines.append(
            f"Participation points - max: {s['max_points']}, "
            f"min: {s['min_points']}, average: {s['avg_points']:.2f}"
        )
        return "\n".join(lines)

    # ----- preview and query --------------------------------------------

    def preview(self, order="asc", limit=10):
        if order not in ("asc", "desc"):
            raise ValueError("排序方式必须为 asc 或 desc")
        ordered = sorted(
            self.employees,
            key=lambda e: e.length_of_employment,
            reverse=(order == "desc"),
        )
        return ordered[:limit]

    def format_preview(self, order="asc", limit=10) -> str:
        rows = self.preview(order, limit)
        direction = "ascending" if order == "asc" else "descending"
        title = f"Top {len(rows)} employees by length of employment ({direction}):"
        table_rows = [
            [i, e.name, e.employee_id, e.department, e.participation_points, e.length_of_employment]
            for i, e in enumerate(rows, start=1)
        ]
        return title + "\n" + format_table(PREVIEW_HEADERS, table_rows)

    def query(self, employee_id):
        target = (employee_id or "").strip()
        for employee in self.employees:
            if employee.employee_id == target:
                return employee
        return None
