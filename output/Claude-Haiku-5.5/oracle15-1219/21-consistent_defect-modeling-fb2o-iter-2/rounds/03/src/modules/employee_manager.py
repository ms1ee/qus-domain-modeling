import csv
import io
import os
from collections import Counter
from datetime import datetime

from modules.fairness import department_code
from utils.file_utils import FileUtils

PREVIEW_SIZE = 10
HEADER_KEYWORDS = ("name", "employee", "id", "point", "tenure", "month",
                   "姓名", "工号", "编号", "积分", "工龄", "司龄")


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


class EmployeeManager:
    """Imports, stores and queries the employee list."""

    def __init__(self):
        self._file_utils = FileUtils()
        self._employees = []
        self._source_file = None
        self._imported_at = None

    @property
    def employees(self):
        return list(self._employees)

    @property
    def source_file(self):
        return self._source_file

    @property
    def imported_at(self):
        return self._imported_at

    def has_employees(self):
        return bool(self._employees)

    def import_file(self, path):
        """Import an employee file. Leaves the current list untouched on failure."""
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在: {path}")
        text = self._file_utils.read_text(path)
        employees = self.parse_text(text)
        self._employees = employees
        self._source_file = os.path.abspath(path)
        self._imported_at = datetime.now()
        return list(employees)

    def parse_text(self, text):
        """Parse CSV/TXT content into employee dicts. Raises EmployeeImportError."""
        non_blank = [(i + 1, line) for i, line in enumerate(text.splitlines()) if line.strip()]
        if not non_blank:
            raise EmployeeImportError("文件内容为空")

        delimiter = self._detect_delimiter(non_blank[0][1])
        rows = []
        for line_no, line in non_blank:
            row = next(csv.reader([line], delimiter=delimiter, skipinitialspace=True), [])
            rows.append((line_no, [cell.strip() for cell in row]))

        if self._is_header(rows[0][1]):
            rows = rows[1:]
        if not rows:
            raise EmployeeImportError("文件不包含任何员工记录")

        employees = []
        seen_ids = set()
        for line_no, fields in rows:
            employee = self._parse_row(line_no, fields)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行: 员工编号重复 ({employee['employee_id']})")
            seen_ids.add(employee["employee_id"])
            employees.append(employee)
        return employees

    def _detect_delimiter(self, line):
        if "\t" in line:
            return "\t"
        if ";" in line and "," not in line:
            return ";"
        return ","

    def _is_int(self, value):
        try:
            int(value)
            return True
        except (TypeError, ValueError):
            return False

    def _is_header(self, fields):
        if len(fields) < 3:
            return False
        points_cell = fields[2].lower()
        if self._is_int(fields[2]):
            return False
        return any(keyword in points_cell for keyword in HEADER_KEYWORDS)

    def _parse_row(self, line_no, fields):
        if len(fields) < 4 or any(field == "" for field in fields[:4]):
            raise EmployeeImportError(
                f"第{line_no}行: 字段缺失，必须包含姓名、员工编号、参与积分、工龄(月)四个字段")

        name, employee_id, points_text, tenure_text = fields[0], fields[1], fields[2], fields[3]

        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeImportError(
                f"第{line_no}行: 员工编号格式错误（前两位须为数字部门代码）: {employee_id}")
        if not self._is_int(points_text):
            raise EmployeeImportError(f"第{line_no}行: 参与积分必须为整数: {points_text}")
        if not self._is_int(tenure_text):
            raise EmployeeImportError(f"第{line_no}行: 工龄必须为整数(月): {tenure_text}")
        tenure = int(tenure_text)
        if tenure < 0:
            raise EmployeeImportError(f"第{line_no}行: 工龄不能为负数: {tenure_text}")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": int(points_text),
            "tenure": tenure,
        }

    def summary(self):
        """Return summary statistics as a dict, or None if no employees are loaded."""
        if not self._employees:
            return None
        total = len(self._employees)
        counts = Counter(department_code(e["employee_id"]) for e in self._employees)
        departments = [(code, counts[code], counts[code] / total) for code in sorted(counts)]
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(scores),
            "min_points": min(scores),
            "average_points": sum(scores) / total,
        }

    def format_summary(self):
        summary = self.summary()
        if summary is None:
            return "No employee list loaded."
        lines = [
            "========== Employee Statistics ==========",
            f"Source file: {self._source_file}",
            f"Imported at: {self._imported_at:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {summary['total']}",
            "",
            "Department headcount ratios (first 2 digits of employee ID):",
        ]
        for code, count, ratio in summary["departments"]:
            lines.append(f"  Dept {code}: {count} ({ratio * 100:.2f}%)")
        lines += [
            "",
            "Participation points distribution:",
            f"  Maximum: {summary['max_points']}",
            f"  Minimum: {summary['min_points']}",
            f"  Average: {summary['average_points']:.2f}",
        ]
        return "\n".join(lines)

    def preview(self, descending=False, limit=PREVIEW_SIZE):
        """Top N records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id):
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return employee
        return None

    @staticmethod
    def format_employee_row(index, employee):
        return (f"{index}. {employee['name']} | ID: {employee['employee_id']} | "
                f"Dept: {department_code(employee['employee_id'])} | "
                f"Points: {employee['score']} | Tenure: {employee['tenure']} months")
