"""Employee list import, statistics, preview and query."""

import os
import re
from datetime import datetime

from utils.file_utils import FileUtils

HEADER_NAME_WORDS = {"name", "姓名"}
HEADER_ID_WORDS = {"employee_id", "employee id", "id", "工号", "员工编号"}
EMPLOYEE_ID_PATTERN = re.compile(r"\d{2}[0-9A-Za-z_\-]*")


class EmployeeImportError(Exception):
    """Raised when an employee list file is missing fields or has an incorrect format."""


def department_code(employee_id):
    """Department code is parsed from the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


def split_fields(line):
    """Split a line by comma, tab, semicolon or full-width comma; fall back to whitespace."""
    for delimiter in (",", "\t", ";", "，"):
        if delimiter in line:
            return [part.strip() for part in line.split(delimiter)]
    return line.split()


def _is_header(fields):
    if not fields:
        return False
    if fields[0].lower() in HEADER_NAME_WORDS:
        return True
    return len(fields) > 1 and fields[1].lower() in HEADER_ID_WORDS


def _parse_non_negative_int(value, label, line_no):
    try:
        number = int(value)
    except ValueError:
        raise EmployeeImportError(f"第{line_no}行的{label}必须为整数，导入已终止。")
    if number < 0:
        raise EmployeeImportError(f"第{line_no}行的{label}不能为负数，导入已终止。")
    return number


class EmployeeList:
    """Holds the imported employee list and provides statistics and queries."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self.source_file_name = ""
        self.imported_at = None

    @property
    def total_count(self):
        return len(self.employees)

    def import_file(self, path):
        """Import employees from a CSV/text file. Raises EmployeeImportError on bad data."""
        lines = FileUtils().read_lines(path)
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file_name = os.path.basename(path)
        self.imported_at = datetime.now()
        return employees

    def parse_lines(self, lines):
        """Parse raw lines into employee dicts with keys name, employee_id, score, tenure."""
        records = []
        seen_ids = set()
        header_checked = False
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff")
            if not line or line.startswith("#"):
                continue
            fields = split_fields(line)
            if not header_checked:
                header_checked = True
                if _is_header(fields):
                    continue
            if len(fields) < 4 or any(not field for field in fields[:4]):
                raise EmployeeImportError(
                    f"第{line_no}行数据缺少必要字段（需要：姓名、工号、参与积分、工龄），导入已终止。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(f"第{line_no}行字段数量过多（应为4个字段），导入已终止。")
            name, employee_id, points_text, tenure_text = fields
            if not EMPLOYEE_ID_PATTERN.fullmatch(employee_id):
                raise EmployeeImportError(
                    f"第{line_no}行的工号格式错误（工号前两位必须为数字，用于解析部门），导入已终止。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行的工号 {employee_id} 重复，导入已终止。")
            score = _parse_non_negative_int(points_text, "参与积分", line_no)
            tenure = _parse_non_negative_int(tenure_text, "工龄（月）", line_no)
            seen_ids.add(employee_id)
            records.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": score,
                    "tenure": tenure,
                }
            )
        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")
        return records

    def statistics(self):
        """Return summary statistics of the loaded list."""
        if not self.employees:
            raise ValueError("No employee list loaded.")
        total = len(self.employees)
        scores = [emp["score"] for emp in self.employees]
        counts = {}
        for emp in self.employees:
            dept = department_code(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        departments = [
            {"department": dept, "headcount": count, "proportion": count / total}
            for dept, count in sorted(counts.items())
        ]
        return {
            "total_people": total,
            "max_points": max(scores),
            "min_points": min(scores),
            "average_points": sum(scores) / total,
            "departments": departments,
        }

    def preview(self, descending=False):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Return the employee with the exact ID, or None."""
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None
