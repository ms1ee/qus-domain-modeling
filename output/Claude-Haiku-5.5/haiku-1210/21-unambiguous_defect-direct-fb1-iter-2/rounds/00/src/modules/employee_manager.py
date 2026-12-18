"""Employee list import, statistics, preview and query."""

import csv
import io
import re
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(ValueError):
    """Raised when the employee file has missing fields or an incorrect format."""


class EmployeeManager:
    """Manages the loaded employee list."""

    EXPECTED_FIELDS = 4
    PREVIEW_SIZE = 10

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    @property
    def employees(self):
        """Return a shallow copy of the loaded employee list."""
        return list(self._employees)

    def is_loaded(self):
        return bool(self._employees)

    def import_file(self, path):
        """Import an employee file. Returns the number of records imported.

        On any format error an EmployeeImportError is raised and the
        previously loaded list is left untouched.
        """
        text = self._file_utils.read_text(path)
        employees = self.parse_text(text)
        self._employees = employees
        return len(employees)

    def parse_text(self, text):
        """Parse CSV/text content into a list of employee dicts."""
        delimiter = "\t" if ("\t" in text and "," not in text) else ","
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)

        employees = []
        seen_ids = set()
        first_row = True

        for line_no, row in enumerate(reader, start=1):
            fields = [f.strip() for f in row]
            if not any(fields):
                continue
            if fields[0].startswith("#"):
                continue

            is_first = first_row
            first_row = False
            if is_first and fields and fields[0].lower() in ("name", "姓名"):
                # Optional header line
                continue

            if len(fields) != self.EXPECTED_FIELDS:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：应包含4个字段（姓名、工号、参与积分、工作年限），"
                    f"实际包含{len(fields)}个字段。"
                )

            if any(field == "" for field in fields):
                raise EmployeeImportError(
                    f"第{line_no}行缺少必要字段，请检查姓名、工号、参与积分、工作年限是否完整。"
                )

            name, emp_id, score_text, tenure_text = fields

            if not re.fullmatch(r"\d{2}\w*", emp_id):
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号前两位必须为数字（用于识别部门）。"
                )
            if not re.fullmatch(r"\d+", score_text):
                raise EmployeeImportError(
                    f"第{line_no}行参与积分格式错误：参与积分必须为非负整数。"
                )
            if not re.fullmatch(r"\d+", tenure_text):
                raise EmployeeImportError(
                    f"第{line_no}行工作年限格式错误：工作年限必须为非负整数（单位：月）。"
                )
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{emp_id}。")
            seen_ids.add(emp_id)

            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": int(score_text),
                "tenure": int(tenure_text),
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def department_of(employee):
        """Department code is the first 2 digits of the employee ID."""
        return employee["employee_id"][:2]

    def find_by_id(self, employee_id):
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return employee
        return None

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def get_statistics(self):
        if not self._employees:
            return None
        total = len(self._employees)
        dept_counts = Counter(self.department_of(e) for e in self._employees)
        departments = {}
        for dept in sorted(dept_counts):
            count = dept_counts[dept]
            departments[dept] = (count, count / total * 100.0)
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_statistics(self):
        stats = self.get_statistics()
        if stats is None:
            print("No employee data loaded.")
            return
        print("\n----- Employee List Statistics -----")
        print(f"Total number of people: {stats['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for dept, (count, ratio) in stats["departments"].items():
            print(f"  Department {dept}: {count} people ({ratio:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")
        print("------------------------------------")

    # ------------------------------------------------------------------ #
    # Preview
    # ------------------------------------------------------------------ #
    def get_preview(self, descending=False):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def print_preview(self, descending=False):
        if not self._employees:
            print("No employee data loaded.")
            return
        order = "descending" if descending else "ascending"
        print(f"\n----- Preview: top {self.PREVIEW_SIZE} by length of employment ({order}) -----")
        for index, employee in enumerate(self.get_preview(descending), start=1):
            print(
                f"{index:>3}. {employee['name']} | ID: {employee['employee_id']} | "
                f"Dept: {self.department_of(employee)} | Points: {employee['score']} | "
                f"Tenure: {employee['tenure']} months"
            )
        print("-" * 60)
