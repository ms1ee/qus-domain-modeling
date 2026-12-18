"""Employee list management: import, statistics, preview and query."""

import csv
import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


def get_department_code(employee_id):
    """Department code is derived from the first two digits of the employee ID."""
    return employee_id[:2]


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported (message is in Chinese)."""


def format_employee_rows(rows):
    """Format employee dictionaries as a fixed-width table with 1-based indexes."""
    header = (f"{'Index':>5}  {'Name':<12}  {'Employee ID':<12}  "
              f"{'Dept':<6}  {'Points':>8}  {'Tenure(m)':>10}")
    lines = [header, "-" * len(header)]
    for index, emp in enumerate(rows, start=1):
        lines.append(
            f"{index:>5}  {emp['name']:<12}  {emp['employee_id']:<12}  "
            f"{get_department_code(emp['employee_id']):<6}  "
            f"{emp['score']:>8}  {emp['tenure']:>10}"
        )
    return "\n".join(lines)


class EmployeeManager:
    """Manages the imported employee list.

    Each employee is a dict with keys: name, employee_id, score, tenure.
    """

    REQUIRED_FIELDS = 4
    HEADER_NAMES = ("name", "姓名")

    def __init__(self):
        self.employees = []
        self.source_file = None
        self.imported_at = None
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import an employee list from a CSV/text file. Returns the number of records."""
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"错误：文件不存在：{path}")
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"错误：无法读取文件（{exc}）。")
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw lines into employee dictionaries, raising EmployeeImportError on problems."""
        records = []
        seen_ids = set()
        first_record_line = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff")
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line, line_no)
            if first_record_line:
                first_record_line = False
                if fields and fields[0].strip().lower() in self.HEADER_NAMES:
                    continue
            if len(fields) < self.REQUIRED_FIELDS:
                raise EmployeeImportError(
                    f"错误：第 {line_no} 行字段缺失，需要包含：姓名、工号、参与积分、工龄（月）。")
            name, emp_id, points_text, tenure_text = [f.strip() for f in fields[:self.REQUIRED_FIELDS]]
            if not name or not emp_id or not points_text or not tenure_text:
                raise EmployeeImportError(
                    f"错误：第 {line_no} 行存在空字段，需要包含：姓名、工号、参与积分、工龄（月）。")
            if len(emp_id) < 2:
                raise EmployeeImportError(f"错误：第 {line_no} 行工号长度至少为 2 位。")
            if emp_id in seen_ids:
                raise EmployeeImportError(f"错误：第 {line_no} 行工号重复：{emp_id}。")
            points = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄（月）")
            seen_ids.add(emp_id)
            records.append({
                "name": name,
                "employee_id": emp_id,
                "score": points,
                "tenure": tenure,
            })
        if not records:
            raise EmployeeImportError("错误：文件中没有有效的员工记录。")
        return records

    def _split_fields(self, line, line_no):
        try:
            if "," in line:
                return next(csv.reader([line]))
        except csv.Error as exc:
            raise EmployeeImportError(f"错误：第 {line_no} 行 CSV 格式不正确（{exc}）。")
        if "\t" in line:
            return line.split("\t")
        return line.split()

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_label):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(f"错误：第 {line_no} 行的{field_label}必须为整数，实际为“{text}”。")
        if value < 0:
            raise EmployeeImportError(f"错误：第 {line_no} 行的{field_label}必须为非负整数。")
        return value

    # --------------------------------------------------------------- queries
    @property
    def total_count(self):
        return len(self.employees)

    def summary(self):
        """Return summary statistics as a dict (None if no list is loaded)."""
        if not self.employees:
            return None
        total = len(self.employees)
        counts = Counter(get_department_code(e["employee_id"]) for e in self.employees)
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": [(code, counts[code], counts[code] / total) for code in sorted(counts)],
            "max_points": max(scores),
            "min_points": min(scores),
            "avg_points": sum(scores) / total,
        }

    def format_summary(self):
        """Return a human-readable summary text."""
        stats = self.summary()
        if stats is None:
            return "No employee list has been imported."
        lines = [
            f"Source file: {self.source_file}",
            f"Imported at: {self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {stats['total']}",
            "",
            "Department headcount ratios:",
        ]
        for code, count, ratio in stats["departments"]:
            lines.append(f"  Department {code}: {count} ({ratio * 100:.2f}%)")
        lines += [
            "",
            "Participation points distribution:",
            f"  Maximum: {stats['max_points']}",
            f"  Minimum: {stats['min_points']}",
            f"  Average: {stats['avg_points']:.2f}",
        ]
        return "\n".join(lines)

    def preview(self, ascending=True, limit=10):
        """Return up to `limit` employees sorted by length of employment."""
        if not self.employees:
            return []
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        return [dict(e) for e in ordered[:limit]]

    def find_by_id(self, employee_id):
        """Return a copy of the employee with the given ID, or None."""
        key = employee_id.strip()
        for emp in self.employees:
            if emp["employee_id"] == key:
                return dict(emp)
        return None
