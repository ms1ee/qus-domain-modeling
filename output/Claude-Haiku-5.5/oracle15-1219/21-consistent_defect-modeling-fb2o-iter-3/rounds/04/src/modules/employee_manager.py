"""Employee list import, statistics, preview and query."""

import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list file is missing fields or malformed."""


class EmployeeManager:
    """Manages the imported employee list."""

    HEADER_KEYWORDS = ("name", "姓名")
    PREVIEW_LIMIT = 10

    def __init__(self):
        self.employees = []
        self.source_file_name = None
        self.imported_at = None
        self.total_count = 0
        self.file_utils = FileUtils()

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path):
        """Import an employee list from a CSV/TXT file.

        Each record must contain: name, employee ID, participation points
        (non-negative integer), length of employment in months (non-negative integer).
        The list is replaced only if the whole file is valid.
        """
        text = self.file_utils.read_text(path)
        employees = self.parse_text(text)
        self.employees = employees
        self.source_file_name = os.path.basename(path)
        self.imported_at = datetime.now()
        self.total_count = len(employees)
        return employees

    def parse_text(self, text):
        raw_lines = [line.strip() for line in text.splitlines()]
        lines = [(number, line) for number, line in enumerate(raw_lines, start=1) if line]
        if not lines:
            raise EmployeeImportError("文件内容为空。")

        employees = []
        seen_ids = set()
        for position, (line_no, raw) in enumerate(lines):
            fields = self._split_fields(raw)
            if position == 0 and self._is_header(fields):
                continue
            if len(fields) < 4 or any(field == "" for field in fields[:4]):
                raise EmployeeImportError(
                    f"第{line_no}行数据缺失或格式错误，每行必须包含：姓名、工号、参与积分、工龄（月）。"
                )
            name, employee_id, points_text, tenure_text = fields[:4]
            if len(employee_id) < 2:
                raise EmployeeImportError(f"第{line_no}行工号格式错误，工号至少需要2位字符。")
            points = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄（月）")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号 {employee_id} 重复。")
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

    def _split_fields(self, line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _is_header(self, fields):
        if len(fields) < 3:
            return False
        if self._is_int(fields[2]):
            return False
        first = fields[0].lower()
        return any(keyword in first for keyword in self.HEADER_KEYWORDS)

    @staticmethod
    def _is_int(text):
        try:
            int(text)
            return True
        except ValueError:
            return False

    def _parse_non_negative_int(self, text, line_no, field_name):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行的{field_name}必须为整数，当前值为“{text}”。")
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行的{field_name}不能为负数。")
        return value

    # ------------------------------------------------------------------
    # Statistics, preview and query
    # ------------------------------------------------------------------
    @staticmethod
    def department_code(employee_id):
        return employee_id[:2]

    def summarize(self):
        """Return summary statistics for the imported list, or None if empty."""
        if not self.employees:
            return None
        total = len(self.employees)
        counts = Counter(self.department_code(e["employee_id"]) for e in self.employees)
        departments = [(code, counts[code], counts[code] / total) for code in sorted(counts)]
        points = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "points_max": max(points),
            "points_min": min(points),
            "points_avg": sum(points) / total,
        }

    def preview_by_tenure(self, descending=True, limit=None):
        """Return up to 10 records sorted by length of employment."""
        limit = limit if limit is not None else self.PREVIEW_LIMIT
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id):
        for employee in self.employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None
