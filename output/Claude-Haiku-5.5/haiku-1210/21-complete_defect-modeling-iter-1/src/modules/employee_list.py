"""Employee list import, summary, preview and query functionality."""

import os
from datetime import datetime

from utils.file_utils import FileUtils


HEADER_NAMES = {"name", "姓名"}
PREVIEW_SIZE = 10


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


class EmployeeManager:
    """Manages the employee list: import, statistics, preview and query."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []
        self.source_file = None
        self.imported_at = None

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import employees from a CSV/text file.

        Each record must contain: name, employee ID, participation points (integer),
        length of employment in months (integer). Returns a list of employee dicts.
        Raises EmployeeImportError with a Chinese message on any problem.
        """
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"导入失败：文件不存在（{path}）")

        try:
            lines = self.file_utils.read_text(path)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件（{exc}）") from exc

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
                if fields and fields[0].strip().lower() in HEADER_NAMES:
                    continue

            employee = self._parse_record(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"导入终止：第{line_no}行工号 {employee['employee_id']} 重复"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("导入终止：文件中没有有效的员工记录")

        self.employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _parse_record(self, fields, line_no):
        if len(fields) < 4:
            raise EmployeeImportError(
                f"导入终止：第{line_no}行字段缺失（应包含姓名、工号、参与积分、工作年限共4个字段）"
            )
        if len(fields) > 4:
            raise EmployeeImportError(
                f"导入终止：第{line_no}行格式错误（字段数量超过4个）"
            )

        name, employee_id, points_text, tenure_text = fields

        if not name or not employee_id or not points_text or not tenure_text:
            raise EmployeeImportError(f"导入终止：第{line_no}行字段缺失")
        if len(employee_id) < 2:
            raise EmployeeImportError(f"导入终止：第{line_no}行工号格式错误（至少2位）")

        points = self._parse_non_negative_int(points_text, line_no, "参与积分")
        tenure = self._parse_non_negative_int(tenure_text, line_no, "工作年限（月）")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_name):
        try:
            value = int(text)
        except ValueError as exc:
            raise EmployeeImportError(
                f"导入终止：第{line_no}行{field_name}格式错误，必须为整数"
            ) from exc
        if value < 0:
            raise EmployeeImportError(
                f"导入终止：第{line_no}行{field_name}不能为负数"
            )
        return value

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def department_code(employee):
        """Department is the first 2 digits/characters of the employee ID."""
        return employee["employee_id"][:2]

    # ----------------------------------------------------------------- summary
    def summarize(self, employees):
        """Return summary statistics for the given employees."""
        if not employees:
            raise ValueError("员工列表为空，无法统计")
        total = len(employees)
        scores = [e["score"] for e in employees]
        counts = {}
        for employee in employees:
            code = self.department_code(employee)
            counts[code] = counts.get(code, 0) + 1
        departments = [
            {"code": code, "headcount": counts[code], "proportion": counts[code] / total}
            for code in sorted(counts)
        ]
        return {
            "total_count": total,
            "max_points": max(scores),
            "min_points": min(scores),
            "average_points": round(sum(scores) / total, 2),
            "departments": departments,
        }

    def print_summary(self, employees):
        summary = self.summarize(employees)
        print("=== Employee List Summary ===")
        print(f"Total employees: {summary['total_count']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for dept in summary["departments"]:
            print(
                f"  {dept['code']}: {dept['headcount']} person(s) "
                f"({dept['proportion'] * 100:.2f}%)"
            )
        print(
            f"Participation points - max: {summary['max_points']}, "
            f"min: {summary['min_points']}, average: {summary['average_points']:.2f}"
        )

    # ----------------------------------------------------------------- preview
    def preview(self, employees, ascending=True):
        """Return up to 10 employees sorted by length of employment."""
        ordered = sorted(
            employees,
            key=lambda e: (e["tenure"], e["employee_id"]),
            reverse=not ascending,
        )
        return ordered[:PREVIEW_SIZE]

    def print_preview(self, employees, ascending=True):
        if not employees:
            print("No employee data to preview.")
            return
        order = "ascending" if ascending else "descending"
        print(f"=== Preview: top {PREVIEW_SIZE} by length of employment ({order}) ===")
        for index, employee in enumerate(self.preview(employees, ascending), start=1):
            print(f"{index:>3}. ", end="")
            self.print_employee(employee)

    # ------------------------------------------------------------------- query
    @staticmethod
    def query_by_id(employees, employee_id):
        """Return the employee with the exact given ID, or None."""
        target = str(employee_id).strip()
        for employee in employees:
            if employee["employee_id"] == target:
                return employee
        return None

    def print_employee(self, employee):
        print(
            f"Name: {employee['name']} | ID: {employee['employee_id']} | "
            f"Department: {self.department_code(employee)} | "
            f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
        )
