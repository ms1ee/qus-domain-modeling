"""Employee list import, statistics, preview and query."""

import os
from datetime import datetime

from utils.file_utils import FileUtils


class ImportValidationError(Exception):
    """Raised when an employee list file cannot be imported (message in Chinese)."""


class EmployeeList:
    """Holds the imported employee records.

    Each employee is a dict with keys:
        name, employee_id, score (participation points), tenure (months of employment).
    """

    HEADER_KEYWORDS = ("name", "姓名")
    PREVIEW_SIZE = 10
    FIELD_LABELS = "姓名、员工编号、参与积分、在职月数"

    def __init__(self):
        self.source_file = ""
        self.imported_at = None
        self.employees = []
        self._file_utils = FileUtils()

    @property
    def total_count(self):
        return len(self.employees)

    def import_file(self, path):
        """Import a CSV/text employee file.

        Raises ImportValidationError (with a Chinese message) on any problem.
        Returns the number of imported employees.
        """
        if not path or not os.path.isfile(path):
            raise ImportValidationError(f"文件不存在：{path}")
        try:
            lines = self._file_utils.read_text_lines(path)
        except OSError as exc:
            raise ImportValidationError(f"无法读取文件：{exc}") from exc

        employees = self._parse_lines(lines)
        self.employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return self.total_count

    def _parse_lines(self, lines):
        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_record:
                first_record = False
                if self._is_header(fields):
                    continue

            if len(fields) < 4 or any(field == "" for field in fields[:4]):
                raise ImportValidationError(
                    f"第{line_no}行格式错误：缺少必要字段（需要：{self.FIELD_LABELS}）"
                )

            name, employee_id, points_text, tenure_text = fields[:4]
            if len(employee_id) < 2:
                raise ImportValidationError(
                    f"第{line_no}行格式错误：员工编号长度不足（至少需要2位）"
                )
            points = self._parse_non_negative_int(points_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)

            if employee_id in seen_ids:
                raise ImportValidationError(f"第{line_no}行错误：员工编号 {employee_id} 重复")
            seen_ids.add(employee_id)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise ImportValidationError("文件中没有有效的员工记录")
        return employees

    @staticmethod
    def _split_fields(line):
        parts = line.split("\t") if "\t" in line else line.split(",")
        return [part.strip() for part in parts]

    def _is_header(self, fields):
        return any(field.lower() in self.HEADER_KEYWORDS for field in fields)

    @staticmethod
    def _parse_non_negative_int(text, label, line_no):
        try:
            value = int(text)
        except ValueError:
            raise ImportValidationError(
                f"第{line_no}行格式错误：{label}必须为整数（当前值：{text}）"
            )
        if value < 0:
            raise ImportValidationError(f"第{line_no}行格式错误：{label}不能为负数")
        return value

    @staticmethod
    def department_code(employee_id):
        """Department code is parsed from the first 2 digits of the employee ID."""
        return employee_id[:2]

    def statistics(self):
        """Return summary statistics, or None if there are no employees."""
        total = self.total_count
        if total == 0:
            return None

        dept_counts = {}
        for employee in self.employees:
            code = self.department_code(employee["employee_id"])
            dept_counts[code] = dept_counts.get(code, 0) + 1
        departments = [
            {"code": code, "headcount": count, "ratio": count / total}
            for code, count in sorted(dept_counts.items())
        ]

        scores = [employee["score"] for employee in self.employees]
        return {
            "total": total,
            "departments": departments,
            "points": {
                "max": max(scores),
                "min": min(scores),
                "avg": sum(scores) / total,
            },
        }

    def preview(self, descending=False):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:self.PREVIEW_SIZE]

    def query(self, employee_id):
        """Return a copy of the employee with the given ID, or None if not found."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
