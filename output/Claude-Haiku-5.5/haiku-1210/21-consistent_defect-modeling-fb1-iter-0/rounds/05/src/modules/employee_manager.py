"""Employee list import, statistics, preview and query."""

import os
import re
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list file cannot be imported (message in Chinese)."""


_FIELD_SPLIT = re.compile(r"[,，;；\t]")
_HEADER_KEYWORDS = {"name", "姓名"}


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self.source_file = None
        self.imported_at = None

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path):
        """Import employees from a CSV/text file.

        Each record must contain: name, employee ID, participation points
        (integer) and length of employment in months (integer).
        Returns the number of imported employees. On failure an
        EmployeeImportError (Chinese message) is raised and the current
        data is left untouched.
        """
        path = (path or "").strip().strip('"').strip("'")
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")

        try:
            lines = FileUtils().read_text_lines(path)
        except (OSError, UnicodeDecodeError) as error:
            raise EmployeeImportError(f"无法读取文件：{error}")

        employees = []
        seen_ids = set()
        first_record_checked = False

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if not first_record_checked:
                first_record_checked = True
                fields = self._split_fields(line)
                if fields and fields[0].strip().lower() in _HEADER_KEYWORDS:
                    continue  # header row
            employee = self._parse_line(line, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行：员工编号 {employee['employee_id']} 重复"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录")

        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return len(employees)

    @staticmethod
    def _split_fields(line):
        if _FIELD_SPLIT.search(line):
            parts = _FIELD_SPLIT.split(line)
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _parse_line(self, line, line_no):
        fields = self._split_fields(line)
        if len(fields) < 4:
            raise EmployeeImportError(
                f"第{line_no}行：字段缺失（需要：姓名、员工编号、参与积分、工龄月数）"
            )
        if len(fields) > 4:
            raise EmployeeImportError(f"第{line_no}行：字段数量过多，格式不正确")

        name, employee_id, points_text, tenure_text = fields

        if not name:
            raise EmployeeImportError(f"第{line_no}行：姓名缺失")
        if not employee_id:
            raise EmployeeImportError(f"第{line_no}行：员工编号缺失")
        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeImportError(
                f"第{line_no}行：员工编号格式不正确（前两位必须为数字）"
            )
        if not points_text:
            raise EmployeeImportError(f"第{line_no}行：参与积分缺失")
        if not tenure_text:
            raise EmployeeImportError(f"第{line_no}行：工龄月数缺失")
        try:
            points = int(points_text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行：参与积分必须为整数")
        try:
            tenure = int(tenure_text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行：工龄月数必须为整数")
        if points < 0:
            raise EmployeeImportError(f"第{line_no}行：参与积分不能为负数")
        if tenure < 0:
            raise EmployeeImportError(f"第{line_no}行：工龄月数不能为负数")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    @staticmethod
    def department_code(employee_id):
        return employee_id[:2]

    def summary(self):
        """Return summary statistics of the loaded employee list."""
        total = len(self.employees)
        if total == 0:
            return {
                "total_people": 0,
                "max_points": 0,
                "min_points": 0,
                "average_points": 0.0,
                "departments": [],
            }
        scores = [e["score"] for e in self.employees]
        counts = {}
        for emp in self.employees:
            code = self.department_code(emp["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        departments = [
            {
                "code": code,
                "headcount": counts[code],
                "headcount_ratio": counts[code] / total,
            }
            for code in sorted(counts)
        ]
        return {
            "total_people": total,
            "max_points": max(scores),
            "min_points": min(scores),
            "average_points": sum(scores) / total,
            "departments": departments,
        }

    def print_summary(self):
        if not self.employees:
            print("No employee data available.")
            return
        stats = self.summary()
        print("\n=== Import Summary ===")
        print(f"Source file: {self.source_file}")
        print(f"Imported at: {self.imported_at:%Y-%m-%d %H:%M:%S}")
        print(f"Total people: {stats['total_people']}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept in stats["departments"]:
            print(
                f"  Department {dept['code']}: {dept['headcount']} "
                f"({dept['headcount_ratio']:.2%})"
            )
        print("Participation points distribution:")
        print(f"  Maximum: {stats['max_points']}")
        print(f"  Minimum: {stats['min_points']}")
        print(f"  Average: {stats['average_points']:.2f}")

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview(self, order="asc"):
        """Top 10 records sorted by length of employment."""
        reverse = order == "desc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)
        return ordered[: self.PREVIEW_SIZE]

    def print_preview(self, order="asc"):
        if not self.employees:
            print("No employee data available.")
            return
        label = "descending" if order == "desc" else "ascending"
        print(f"\n=== Top {self.PREVIEW_SIZE} by length of employment ({label}) ===")
        self._print_table(self.preview(order))

    def find_by_id(self, employee_id):
        target = (employee_id or "").strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    def print_query(self, employee_id):
        emp = self.find_by_id(employee_id)
        if emp is None:
            print(f"No employee found with ID: {employee_id}")
            return
        print("\n=== Employee Record ===")
        print(f"Name: {emp['name']}")
        print(f"Employee ID: {emp['employee_id']}")
        print(f"Department: {self.department_code(emp['employee_id'])}")
        print(f"Participation points: {emp['score']}")
        print(f"Length of employment (months): {emp['tenure']}")

    def _print_table(self, rows):
        print(f"{'No.':>4}  {'Name':<16} {'Employee ID':<12} {'Dept':<5} "
              f"{'Points':>8} {'Tenure(m)':>10}")
        for index, emp in enumerate(rows, start=1):
            print(
                f"{index:>4}  {emp['name']:<16} {emp['employee_id']:<12} "
                f"{self.department_code(emp['employee_id']):<5} "
                f"{emp['score']:>8} {emp['tenure']:>10}"
            )
