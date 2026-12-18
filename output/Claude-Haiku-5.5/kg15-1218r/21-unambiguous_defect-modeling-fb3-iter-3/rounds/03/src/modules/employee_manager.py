"""Employee list import, summary statistics, preview and query."""

import csv
import datetime
import os
import re
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


HEADER_NAME_KEYS = {"name", "姓名"}
HEADER_POINT_KEYS = {"points", "score", "participation_points", "积分", "参与积分"}
INTEGER_PATTERN = re.compile(r"[+-]?\d+")


def _is_integer(text):
    return bool(INTEGER_PATTERN.fullmatch(text))


class EmployeeManager:
    """Manages the employee list imported from CSV/text files."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self.source_file = None
        self.imported_at = None
        self._file_utils = FileUtils()

    # ----- import --------------------------------------------------------
    def import_file(self, path):
        """Import a CSV/TXT file. Returns the number of imported employees."""
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            content = self._file_utils.read_text(path)
        except (OSError, ValueError) as error:
            raise EmployeeImportError(f"无法读取文件：{error}") from error
        employees = self.parse_content(content.splitlines())
        self.employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.datetime.now()
        return len(employees)

    def parse_content(self, lines):
        """Parse raw lines. Format: name, employee ID, points, length of employment (months)."""
        employees = []
        seen_ids = set()
        first_valid = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_line(line)
            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行字段不足：需要4个字段（姓名、工号、参与积分、工作年限），实际{len(fields)}个"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行字段过多：需要4个字段（姓名、工号、参与积分、工作年限），实际{len(fields)}个"
                )
            name, employee_id, points_text, tenure_text = fields

            if first_valid and self._is_header(fields):
                first_valid = False
                continue
            first_valid = False

            if not name or not employee_id or not points_text or not tenure_text:
                raise EmployeeImportError(f"第{line_no}行存在缺失字段")
            if not (len(employee_id) >= 2 and employee_id[:2].isdigit()):
                raise EmployeeImportError(f"第{line_no}行工号格式错误：工号前两位必须为数字（用于识别部门）")
            if not _is_integer(points_text):
                raise EmployeeImportError(f"第{line_no}行参与积分必须为整数")
            if not _is_integer(tenure_text):
                raise EmployeeImportError(f"第{line_no}行工作年限必须为整数（月）")
            points = int(points_text)
            tenure = int(tenure_text)
            if points < 0 or tenure < 0:
                raise EmployeeImportError(f"第{line_no}行参与积分或工作年限不能为负数")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{employee_id}")
            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })
        if not employees:
            raise EmployeeImportError("文件中没有有效记录")
        return employees

    @staticmethod
    def _split_line(line):
        if "," in line:
            return [field.strip() for field in next(csv.reader([line]))]
        if "\t" in line:
            return [field.strip() for field in line.split("\t")]
        return line.split()

    @staticmethod
    def _is_header(fields):
        name_field = fields[0].strip().lower()
        points_field = fields[2].strip().lower()
        return (name_field in HEADER_NAME_KEYS or points_field in HEADER_POINT_KEYS) and not _is_integer(fields[2])

    # ----- summary -------------------------------------------------------
    def get_summary(self):
        """Return summary statistics as a dictionary."""
        if not self.employees:
            raise ValueError("No employee list loaded")
        total = len(self.employees)
        points = [e["score"] for e in self.employees]
        counter = Counter(e["employee_id"][:2] for e in self.employees)
        departments = [
            {"code": code, "headcount": count, "ratio": count / total}
            for code, count in sorted(counter.items())
        ]
        return {
            "total_people": total,
            "max_points": max(points),
            "min_points": min(points),
            "average_points": sum(points) / total,
            "departments": departments,
        }

    def print_summary(self):
        summary = self.get_summary()
        print("\n==== Employee List Summary ====")
        print(f"Total number of people: {summary['total_people']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for dept in summary["departments"]:
            print(f"  Department {dept['code']}: {dept['headcount']} ({dept['ratio'] * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {summary['max_points']}")
        print(f"  Minimum: {summary['min_points']}")
        print(f"  Average: {summary['average_points']:.2f}")

    # ----- preview / query -----------------------------------------------
    def preview(self, descending=True):
        """Print the top 10 records sorted by length of employment."""
        if not self.employees:
            raise ValueError("No employee list loaded")
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        rows = ordered[: self.PREVIEW_SIZE]
        order_text = "descending" if descending else "ascending"
        print(f"\nTop {len(rows)} records by length of employment ({order_text}):")
        self._print_table(rows)
        return rows

    def find_by_id(self, employee_id):
        for employee in self.employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None

    def print_query_result(self, employee_id):
        employee = self.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID: {employee_id}")
            return None
        self._print_table([employee])
        return employee

    @staticmethod
    def _print_table(rows):
        print(f"{'No.':<5}{'Name':<12}{'Employee ID':<14}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}")
        for index, employee in enumerate(rows, start=1):
            print(
                f"{index:<5}{employee['name']:<12}{employee['employee_id']:<14}"
                f"{employee['employee_id'][:2]:<6}{employee['score']:>8}{employee['tenure']:>11}"
            )
