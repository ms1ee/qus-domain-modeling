"""Employee list import, statistics, preview and query."""

import csv
from datetime import datetime

from utils.file_utils import FileUtils

DEPARTMENT_CODE_LENGTH = 2
PREVIEW_SIZE = 10
EXPECTED_FIELDS = 4
FIELD_LABELS = ("姓名", "工号", "参与积分", "工龄（月）")
HEADER_KEYWORDS = ("name", "employee", "points", "tenure", "months",
                   "姓名", "工号", "积分", "工龄")


class EmployeeImportError(Exception):
    """Raised when an employee list file cannot be imported."""


class EmployeeManager:
    """Holds the imported employee list and provides statistics and queries.

    Each employee is a dict with keys:
        "name", "employee_id", "score" (participation points), "tenure" (months).
    """

    def __init__(self):
        self.employees = []
        self.source_file_path = None
        self.imported_at = None
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import an employee list from a CSV/TXT file and return the employees."""
        text = self._file_utils.read_text(path)
        employees = self.parse_text(text)
        self.employees = employees
        self.source_file_path = path
        self.imported_at = datetime.now()
        return employees

    def parse_text(self, text):
        """Parse employee list text. Format per line: name, employee ID, points, tenure(months).

        A first line that looks like a header is skipped automatically.
        Raises EmployeeImportError with a Chinese message on any format problem.
        """
        lines = [line for line in text.splitlines() if line.strip()]
        if not lines:
            raise EmployeeImportError("导入失败：文件内容为空。")

        employees = []
        seen_ids = set()
        for line_no, line in enumerate(lines, start=1):
            fields = self._split_line(line)
            if line_no == 1 and self._is_header(fields):
                continue
            employees.append(self._build_employee(fields, line_no, seen_ids))

        if not employees:
            raise EmployeeImportError("导入失败：没有有效的员工记录。")
        return employees

    def _split_line(self, line):
        for delimiter in ("\t", ",", ";"):
            if delimiter in line:
                row = next(csv.reader([line], delimiter=delimiter, skipinitialspace=True))
                return [field.strip() for field in row]
        return [line.strip()]

    def _is_header(self, fields):
        if len(fields) != EXPECTED_FIELDS:
            return False
        joined = " ".join(fields).lower()
        return any(keyword in joined for keyword in HEADER_KEYWORDS)

    def _build_employee(self, fields, line_no, seen_ids):
        if len(fields) != EXPECTED_FIELDS:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行字段数量不正确，应包含4个字段"
                f"（姓名、工号、参与积分、工龄（月）），实际为{len(fields)}个字段。"
            )
        for label, value in zip(FIELD_LABELS, fields):
            if not value:
                raise EmployeeImportError(f"导入失败：第{line_no}行缺少“{label}”字段。")

        name, employee_id, points_text, tenure_text = fields
        if len(employee_id) < DEPARTMENT_CODE_LENGTH:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行工号“{employee_id}”长度不足，无法解析部门代码。"
            )
        if employee_id in seen_ids:
            raise EmployeeImportError(f"导入失败：第{line_no}行工号“{employee_id}”重复。")
        seen_ids.add(employee_id)

        score = self._parse_non_negative_int(points_text, line_no, "参与积分")
        tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄（月）")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    def _parse_non_negative_int(self, text, line_no, label):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行“{label}”必须为整数，实际为“{text}”。"
            )
        if value < 0:
            raise EmployeeImportError(f"导入失败：第{line_no}行“{label}”不能为负数。")
        return value

    # -------------------------------------------------------------- statistics
    def build_summary(self):
        """Return summary statistics as a dict, or None if no employees are loaded."""
        total = len(self.employees)
        if total == 0:
            return None
        counts = {}
        for employee in self.employees:
            code = employee["employee_id"][:DEPARTMENT_CODE_LENGTH]
            counts[code] = counts.get(code, 0) + 1
        departments = [
            {"code": code, "headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        ]
        scores = [employee["score"] for employee in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_summary(self):
        """Return the human-readable summary statistics text."""
        summary = self.build_summary()
        if summary is None:
            return "No employee data loaded."
        lines = [
            "----- Employee List Summary -----",
            f"Total employees: {summary['total']}",
            "Department headcount ratios (department = first 2 digits of employee ID):",
        ]
        for dept in summary["departments"]:
            lines.append(
                f"  Dept {dept['code']}: {dept['headcount']} person(s), "
                f"{dept['ratio'] * 100:.2f}%"
            )
        lines.append(
            f"Participation points - max: {summary['score_max']}, "
            f"min: {summary['score_min']}, average: {summary['score_avg']:.2f}"
        )
        return "\n".join(lines)

    # ------------------------------------------------------ preview and query
    def preview(self, descending=True):
        """Return up to 10 employees sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        key = (employee_id or "").strip()
        for employee in self.employees:
            if employee["employee_id"] == key:
                return employee
        return None


def format_employee_table(records):
    """Format a list of employee dicts as a text table."""
    if not records:
        return "No records to display."
    header = (f"{'No.':>4}  {'Name':<12}  {'Employee ID':<12}  {'Dept':<6}  "
              f"{'Points':>8}  {'Tenure(m)':>9}")
    lines = [header, "-" * len(header)]
    for index, employee in enumerate(records, start=1):
        lines.append(
            f"{index:>4}  {employee['name']:<12}  {employee['employee_id']:<12}  "
            f"{employee['employee_id'][:DEPARTMENT_CODE_LENGTH]:<6}  "
            f"{employee['score']:>8}  {employee['tenure']:>9}"
        )
    return "\n".join(lines)
