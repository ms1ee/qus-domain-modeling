"""Employee list import, summary statistics, preview and query."""

import re

from utils.file_utils import FileUtils


class ImportFailedError(Exception):
    """Raised when the employee list cannot be imported."""


HEADER_NAMES = {"name", "姓名"}
HEADER_SCORES = {"points", "score", "积分", "参与积分"}
MIN_ID_LENGTH = 2
PREVIEW_SIZE = 10


def split_fields(line):
    """Split a record line by comma, tab, or semicolon; fall back to whitespace."""
    line = line.replace("，", ",").replace("；", ";")
    for delimiter in (",", "\t", ";"):
        if delimiter in line:
            return [field.strip() for field in line.split(delimiter)]
    return line.split()


def parse_non_negative_int(text):
    """Return the integer value of a non-negative decimal string, or None."""
    if re.fullmatch(r"[0-9]+", text):
        return int(text)
    return None


def print_records(records):
    """Print employee records as a table."""
    print(f"{'No.':>4}  {'Name':<12}  {'Employee ID':<12}  {'Points':>6}  {'Tenure(m)':>9}")
    for index, emp in enumerate(records, start=1):
        print(f"{index:>4}  {emp['name']:<12}  {emp['employee_id']:<12}  "
              f"{emp['score']:>6}  {emp['tenure']:>9}")


class EmployeeManager:
    """Manages the employee list."""

    def __init__(self):
        self.employees = []
        self._files = FileUtils()

    def import_file(self, path):
        """Import employees from a CSV/text file.

        Each record: name, employee ID, participation points (integer),
        length of employment in months (integer). Any error aborts the import
        and leaves the current list unchanged.
        Returns the number of imported records.
        """
        try:
            lines = self._files.read_text(path)
        except (OSError, ValueError) as exc:
            raise ImportFailedError(f"无法读取文件：{exc}") from exc

        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue
            fields = split_fields(line)
            if first_record:
                first_record = False
                if self._is_header(fields):
                    continue
            emp = self._parse_record(fields, line_no, seen_ids)
            seen_ids.add(emp["employee_id"])
            employees.append(emp)

        if not employees:
            raise ImportFailedError("文件中没有有效的员工记录。")
        self.employees = employees
        return len(employees)

    @staticmethod
    def _is_header(fields):
        first = fields[0].lower() if fields else ""
        score_field = fields[2].lower() if len(fields) > 2 else ""
        return first in HEADER_NAMES or score_field in HEADER_SCORES

    @staticmethod
    def _parse_record(fields, line_no, seen_ids):
        if len(fields) < 4 or any(not field for field in fields[:4]):
            raise ImportFailedError(
                f"第{line_no}行：字段缺失。每行必须包含：姓名、工号、参与积分、在职月数。")
        if len(fields) > 4:
            raise ImportFailedError(f"第{line_no}行：字段数量过多，格式不正确。")
        name, emp_id, score_text, tenure_text = fields
        if len(emp_id) < MIN_ID_LENGTH or any(ch.isspace() for ch in emp_id):
            raise ImportFailedError(
                f"第{line_no}行：工号格式不正确（至少2位，前两位为部门代码，不能包含空格）。")
        if emp_id in seen_ids:
            raise ImportFailedError(f"第{line_no}行：工号 {emp_id} 重复。")
        score = parse_non_negative_int(score_text)
        if score is None:
            raise ImportFailedError(f"第{line_no}行：参与积分必须为非负整数。")
        tenure = parse_non_negative_int(tenure_text)
        if tenure is None:
            raise ImportFailedError(f"第{line_no}行：在职月数必须为非负整数。")
        return {"name": name, "employee_id": emp_id, "score": score, "tenure": tenure}

    @staticmethod
    def department_of(emp_id):
        """Department code = first 2 characters of the employee ID."""
        return emp_id[:2]

    def department_counts(self, employees=None):
        """Return a dict mapping department code to headcount."""
        employees = self.employees if employees is None else employees
        counts = {}
        for emp in employees:
            dept = self.department_of(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        return counts

    def print_summary(self):
        """Print total headcount, department ratios and points statistics."""
        if not self.employees:
            print("No employee data loaded.")
            return
        total = len(self.employees)
        print("=== Employee List Summary ===")
        print(f"Total employees: {total}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        counts = self.department_counts()
        for dept in sorted(counts):
            count = counts[dept]
            print(f"  Dept {dept}: {count} ({count / total * 100:.2f}%)")
        scores = [emp["score"] for emp in self.employees]
        print(f"Participation points: max={max(scores)}, min={min(scores)}, "
              f"average={sum(scores) / total:.2f}")

    def preview(self, descending=True):
        """Print and return the top 10 records sorted by length of employment."""
        if not self.employees:
            print("No employee data loaded.")
            return []
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"],
                         reverse=descending)[:PREVIEW_SIZE]
        order_text = "descending" if descending else "ascending"
        print(f"Top {PREVIEW_SIZE} by length of employment ({order_text}):")
        print_records(ordered)
        return ordered

    def query_by_id(self, emp_id):
        """Return the employee with the exact employee ID, or None."""
        emp_id = emp_id.strip()
        for emp in self.employees:
            if emp["employee_id"] == emp_id:
                return emp
        return None
