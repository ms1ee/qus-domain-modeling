"""Employee list import, statistics, preview and query."""

import csv
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


HEADER_NAMES = {"name", "姓名"}


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported (message in Chinese)."""


def department_of(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeListManager:
    """Imports and holds the employee list."""

    def __init__(self):
        self.employees = []
        self.source_file = None
        self.imported_at = None

    def import_file(self, path):
        """Import a CSV/TXT file. Fields: name, employee ID, participation points, tenure (months).

        Raises EmployeeImportError with a Chinese message on any failure.
        """
        try:
            text = FileUtils().read_text_file(path)
        except (OSError, UnicodeDecodeError):
            raise EmployeeImportError(f"文件不存在或无法读取：{path}")

        employees = self.parse_text(text)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return employees

    def parse_text(self, text):
        numbered = [(no, line) for no, line in enumerate(text.splitlines(), start=1) if line.strip()]
        if not numbered:
            raise EmployeeImportError("文件为空，未导入任何员工记录。")

        first_line = numbered[0][1]
        if "\t" in first_line:
            delimiter = "\t"
        elif ";" in first_line:
            delimiter = ";"
        else:
            delimiter = ","

        employees = []
        seen_ids = set()
        skip_header = False
        first_row = True

        for lineno, raw in numbered:
            row = [cell.strip() for cell in next(csv.reader([raw], delimiter=delimiter))]
            if first_row:
                first_row = False
                if row and row[0].lower() in HEADER_NAMES:
                    skip_header = True
            if skip_header and lineno == numbered[0][0]:
                continue

            if len(row) != 4:
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：每行必须包含姓名、工号、参与积分、工龄（月）共 4 个字段，"
                    f"当前为 {len(row)} 个字段。"
                )

            name, employee_id, points_text, tenure_text = row
            if not name:
                raise EmployeeImportError(f"第{lineno}行缺少字段：姓名。")
            if not employee_id:
                raise EmployeeImportError(f"第{lineno}行缺少字段：工号。")
            if not points_text:
                raise EmployeeImportError(f"第{lineno}行缺少字段：参与积分。")
            if not tenure_text:
                raise EmployeeImportError(f"第{lineno}行缺少字段：工龄（月）。")

            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(f"第{lineno}行工号格式错误：工号前两位必须为数字。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{lineno}行工号重复：{employee_id}。")

            try:
                points = int(points_text)
            except ValueError:
                raise EmployeeImportError(f"第{lineno}行参与积分必须为整数：{points_text}。")
            if points < 0:
                raise EmployeeImportError(f"第{lineno}行参与积分必须为非负整数：{points_text}。")

            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"第{lineno}行工龄（月）必须为整数：{tenure_text}。")
            if tenure < 0:
                raise EmployeeImportError(f"第{lineno}行工龄（月）必须为非负整数：{tenure_text}。")

            seen_ids.add(employee_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": points,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees


def compute_statistics(employees):
    """Summary statistics: total, department ratios, points max/min/average."""
    total = len(employees)
    counts = Counter(department_of(e["employee_id"]) for e in employees)
    departments = {}
    for dept in sorted(counts):
        departments[dept] = (counts[dept], counts[dept] / total if total else 0.0)

    points = [e["score"] for e in employees]
    return {
        "total": total,
        "departments": departments,
        "points_max": max(points) if points else 0,
        "points_min": min(points) if points else 0,
        "points_average": (sum(points) / total) if total else 0.0,
    }


def top_by_tenure(employees, descending=True, limit=10):
    """Top records sorted by length of employment."""
    return sorted(employees, key=lambda e: e["tenure"], reverse=descending)[:limit]


def find_by_id(employees, employee_id):
    """Exact employee ID lookup. Returns the record or None."""
    for e in employees:
        if e["employee_id"] == employee_id:
            return e
    return None
