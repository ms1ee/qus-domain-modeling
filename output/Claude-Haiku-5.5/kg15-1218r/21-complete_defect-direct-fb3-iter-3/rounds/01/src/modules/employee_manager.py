"""Employee list import, statistics, preview and query."""

import re

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list file is invalid."""


HEADER_KEYWORDS = {"name", "姓名"}
INTEGER_PATTERN = re.compile(r"\d+")
EMPLOYEE_ID_PATTERN = re.compile(r"\d{2}[0-9A-Za-z]*")


class EmployeeManager:
    """Manages the employee list used by the lottery."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path):
        """Import employees from a CSV/text file. Terminates with an error on invalid data."""
        text = self.file_utils.read_text(path)
        self.employees = self.parse_text(text)
        return self.employees

    def parse_text(self, text):
        """Parse CSV/text content: name, employee ID, participation points, tenure (months)."""
        raw_lines = [(no, line.replace("，", ",")) for no, line in enumerate(text.splitlines(), start=1)]
        lines = [(no, line) for no, line in raw_lines if line.strip()]
        if not lines:
            raise EmployeeImportError("文件为空，未导入任何员工记录。")

        delimiter = self._detect_delimiter(lines[0][1])
        first_fields = self._split(lines[0][1], delimiter)
        start = 0
        if first_fields and first_fields[0].lower() in HEADER_KEYWORDS:
            start = 1

        employees = []
        seen_ids = set()
        for line_no, raw in lines[start:]:
            fields = self._split(raw, delimiter)
            employee = self._build_employee(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(f"第{line_no}行：工号 {employee['employee_id']} 重复。")
            seen_ids.add(employee["employee_id"])
            employees.append(employee)
        return employees

    @staticmethod
    def _detect_delimiter(line):
        if "," in line:
            return ","
        if "\t" in line:
            return "\t"
        return None

    @staticmethod
    def _split(line, delimiter):
        if delimiter is None:
            return line.split()
        return [field.strip() for field in line.split(delimiter)]

    @staticmethod
    def _build_employee(fields, line_no):
        if len(fields) < 4 or any(field == "" for field in fields[:4]):
            raise EmployeeImportError(
                f"第{line_no}行格式错误：必须包含姓名、工号、参与积分、司龄(月)四个字段，且不能为空。"
            )
        if len(fields) > 4:
            raise EmployeeImportError(f"第{line_no}行格式错误：字段数量超过4个。")

        name, employee_id, score_text, tenure_text = fields
        if not EMPLOYEE_ID_PATTERN.fullmatch(employee_id):
            raise EmployeeImportError(f"第{line_no}行格式错误：工号必须以两位数字开头，且只能包含字母和数字。")
        if not INTEGER_PATTERN.fullmatch(score_text):
            raise EmployeeImportError(f"第{line_no}行格式错误：参与积分必须为非负整数。")
        if not INTEGER_PATTERN.fullmatch(tenure_text):
            raise EmployeeImportError(f"第{line_no}行格式错误：司龄(月)必须为非负整数。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": int(score_text),
            "tenure": int(tenure_text),
        }

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    @staticmethod
    def get_department(employee):
        """Department is the first 2 digits of the employee ID."""
        return employee["employee_id"][:2]

    def summarize(self, employees):
        """Return summary statistics for the employee list."""
        total = len(employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": 0,
                "score_min": 0,
                "score_avg": 0.0,
            }
        counts = {}
        for employee in employees:
            dept = self.get_department(employee)
            counts[dept] = counts.get(dept, 0) + 1
        departments = {
            dept: (count, count / total) for dept, count in sorted(counts.items())
        }
        scores = [employee["score"] for employee in employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_summary(self, employees=None):
        """Print summary statistics."""
        employees = self.employees if employees is None else employees
        if not employees:
            print("No employee data loaded.")
            return
        summary = self.summarize(employees)
        print("=" * 60)
        print("Employee List Summary")
        print("=" * 60)
        print(f"Total employees: {summary['total']}")
        print("Department headcount ratios (by first 2 digits of employee ID):")
        for dept, (count, ratio) in summary["departments"].items():
            print(f"  Dept {dept}: {count} ({ratio * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {summary['score_max']}")
        print(f"  Minimum: {summary['score_min']}")
        print(f"  Average: {summary['score_avg']:.2f}")
        print("=" * 60)

    # ------------------------------------------------------------------
    # Preview and query
    # ------------------------------------------------------------------
    def preview(self, employees=None, order="desc"):
        """Return top 10 records sorted by length of employment."""
        employees = self.employees if employees is None else employees
        reverse = order == "desc"
        ordered = sorted(employees, key=lambda item: item["tenure"], reverse=reverse)
        return ordered[:10]

    def print_preview(self, order="desc", employees=None):
        """Print top 10 records sorted by tenure."""
        records = self.preview(employees, order)
        label = "descending" if order == "desc" else "ascending"
        print(f"Top 10 records by length of employment ({label}):")
        if not records:
            print("  No records.")
            return
        for index, employee in enumerate(records, start=1):
            print(
                f"  {index:>2}. {employee['name']} | ID: {employee['employee_id']} | "
                f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
            )

    def query_by_id(self, employee_id, employees=None):
        """Precise query by employee ID. Returns the employee dict or None."""
        employees = self.employees if employees is None else employees
        target = str(employee_id).strip()
        for employee in employees:
            if employee["employee_id"] == target:
                return employee
        return None
