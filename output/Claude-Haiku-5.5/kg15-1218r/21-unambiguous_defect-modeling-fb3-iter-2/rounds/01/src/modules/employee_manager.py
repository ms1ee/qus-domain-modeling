"""Employee list import, summary statistics, preview and precise query."""

import csv
import os
import re
from collections import Counter
from datetime import datetime

from modules.models import Employee
from utils.file_utils import FileUtils

_INTEGER_PATTERN = re.compile(r"^[+-]?\d+$")
_HEADER_KEYWORDS = ("name", "id", "point", "tenure", "month", "姓名", "工号", "积分", "月")


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []
        self.source_file_path = None
        self.imported_at = None

    # ----- import -------------------------------------------------------
    def import_file(self, path):
        """Import an employee CSV/TXT file. Returns the number of imported employees."""
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"导入失败：文件不存在 -> {path}")
        try:
            lines = self.file_utils.read_text_lines(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件（{exc}）。")
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file_path = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw lines into Employee objects. Raises EmployeeImportError on any problem."""
        numbered = [(no, line) for no, line in enumerate(lines, start=1) if line.strip()]
        if not numbered:
            raise EmployeeImportError("导入失败：文件为空，没有有效记录。")

        first_line = numbered[0][1]
        delimiter = "\t" if ("\t" in first_line and "," not in first_line) else ","

        rows = []
        for line_no, line in numbered:
            try:
                fields = next(csv.reader([line], delimiter=delimiter))
            except csv.Error as exc:
                raise EmployeeImportError(f"第{line_no}行格式错误：无法解析（{exc}）。导入已终止。")
            rows.append((line_no, [field.strip() for field in fields]))

        if self._looks_like_header(rows[0][1]):
            rows = rows[1:]
        if not rows:
            raise EmployeeImportError("导入失败：文件中没有员工记录。")

        employees = []
        seen_ids = set()
        for line_no, fields in rows:
            employee = self._parse_row(line_no, fields)
            if employee.employee_id in seen_ids:
                raise self._error(line_no, f"工号 '{employee.employee_id}' 重复")
            seen_ids.add(employee.employee_id)
            employees.append(employee)
        return employees

    @staticmethod
    def _looks_like_header(fields):
        if len(fields) != 4:
            return False
        if _INTEGER_PATTERN.match(fields[2]) or _INTEGER_PATTERN.match(fields[3]):
            return False
        joined = " ".join(fields).lower()
        return any(keyword in joined for keyword in _HEADER_KEYWORDS)

    @staticmethod
    def _error(line_no, reason):
        return EmployeeImportError(f"第{line_no}行格式错误：{reason}。导入已终止。")

    def _parse_row(self, line_no, fields):
        if len(fields) != 4:
            raise self._error(
                line_no,
                f"应包含4个字段（姓名、工号、参与积分、在职月数），实际为{len(fields)}个字段",
            )
        name, employee_id, points_text, tenure_text = fields
        if not name:
            raise self._error(line_no, "姓名字段缺失")
        if not employee_id:
            raise self._error(line_no, "工号字段缺失")
        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise self._error(line_no, "工号前两位必须为数字（用于识别部门）")
        if not points_text:
            raise self._error(line_no, "参与积分字段缺失")
        if not _INTEGER_PATTERN.match(points_text):
            raise self._error(line_no, "参与积分必须为整数")
        if not tenure_text:
            raise self._error(line_no, "在职月数字段缺失")
        if not _INTEGER_PATTERN.match(tenure_text):
            raise self._error(line_no, "在职月数必须为整数")
        points = int(points_text)
        tenure = int(tenure_text)
        if points < 0 or tenure < 0:
            raise self._error(line_no, "参与积分和在职月数不能为负数")
        return Employee(name, employee_id, points, tenure)

    # ----- statistics ---------------------------------------------------
    def is_loaded(self):
        return bool(self.employees)

    def total_count(self):
        return len(self.employees)

    def department_stats(self):
        """Return a list of (department code, headcount, headcount ratio) sorted by code."""
        counter = Counter(employee.department_code for employee in self.employees)
        total = len(self.employees)
        return [(code, counter[code], counter[code] / total) for code in sorted(counter)]

    def points_stats(self):
        """Return dict with max, min and average participation points."""
        points = [employee.participation_points for employee in self.employees]
        return {
            "max": max(points),
            "min": min(points),
            "avg": sum(points) / len(points),
        }

    # ----- preview and query -------------------------------------------
    def preview(self, descending=False):
        """Top 10 records sorted by length of employment (ascending by default)."""
        ordered = sorted(
            self.employees,
            key=lambda employee: employee.length_of_employment_months,
            reverse=descending,
        )
        return ordered[: self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Return the employee with exactly this employee ID, or None."""
        key = (employee_id or "").strip()
        for employee in self.employees:
            if employee.employee_id == key:
                return employee
        return None

    def to_engine_list(self):
        """Employees in the dict format used by LotteryEngine."""
        return [employee.to_engine_dict() for employee in self.employees]
