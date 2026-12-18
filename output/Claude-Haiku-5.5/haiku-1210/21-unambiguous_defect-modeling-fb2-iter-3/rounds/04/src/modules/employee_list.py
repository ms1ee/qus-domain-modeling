"""Employee list management: import, statistics, preview and query."""

import os
import re
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats_utils import mean

PREVIEW_SIZE = 10

_HEADER_FIELDS = {
    "name", "姓名", "employee id", "employee_id", "id", "工号",
    "points", "积分", "tenure", "工龄", "在司月数",
}
_DELIMITER_CHARS = (",", "\uff0c", "\t")
_DELIMITER_PATTERN = re.compile(r"\s*[,\uff0c\t]\s*")
_EMPLOYEE_ID_PATTERN = re.compile(r"\d{2}[0-9A-Za-z]*")


class ListImportError(Exception):
    """Raised when the employee list file cannot be imported."""


def department_of(employee):
    """Return the department code of an employee (first 2 digits of the ID)."""
    code = employee.get("department")
    if code:
        return code
    return str(employee["employee_id"])[:2]


def format_employee_table(employees):
    """Render employees as a fixed-width text table with sequence numbers."""
    header = f"{'No.':>4}  {'Name':<12}{'Employee ID':<14}{'Dept':<8}{'Points':>8}{'Tenure(m)':>11}"
    lines = [header, "-" * len(header)]
    for index, employee in enumerate(employees, start=1):
        lines.append(
            f"{index:>4}  {employee['name']:<12}{employee['employee_id']:<14}"
            f"{department_of(employee):<8}{employee['score']:>8}{employee['tenure']:>11}"
        )
    return "\n".join(lines)


class EmployeeList:
    """Holds the imported employee list and provides statistics and lookup."""

    def __init__(self):
        self.source_file = None
        self.imported_at = None
        self.employees = []
        self._file_utils = FileUtils()

    @property
    def total_count(self):
        return len(self.employees)

    def is_loaded(self):
        return bool(self.employees)

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path):
        """Import a CSV/text employee file. Returns the number of records imported.

        Each line must contain: name, employee ID, participation points (integer),
        length of employment in months (integer). A header line is optional.
        Raises ListImportError (with a Chinese message) on any format problem.
        """
        path = (path or "").strip().strip('"').strip("'")
        if not path or not os.path.isfile(path):
            raise ListImportError(f"文件不存在：{path}")
        try:
            lines = self._file_utils.read_lines(path)
        except OSError as exc:
            raise ListImportError(f"无法读取文件：{exc}") from exc

        employees = []
        seen_ids = set()
        first_content_line = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_content_line:
                first_content_line = False
                if any(field.lower() in _HEADER_FIELDS for field in fields):
                    continue
            employee = self._parse_record(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise ListImportError(f"第{line_no}行：工号 {employee['employee_id']} 重复")
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise ListImportError("文件中没有有效的员工数据")

        self.employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(employees)

    @staticmethod
    def _split_fields(line):
        if any(ch in line for ch in _DELIMITER_CHARS):
            return [field.strip() for field in _DELIMITER_PATTERN.split(line)]
        return line.split()

    def _parse_record(self, fields, line_no):
        if len(fields) < 4 or any(not field for field in fields[:4]):
            raise ListImportError(
                f"第{line_no}行：字段缺失，每行必须包含姓名、工号、参与积分、在司月数四个字段"
            )
        if len(fields) > 4:
            raise ListImportError(f"第{line_no}行：字段数量过多，应为4个字段")
        name, employee_id, points_text, tenure_text = fields
        if not _EMPLOYEE_ID_PATTERN.fullmatch(employee_id):
            raise ListImportError(
                f"第{line_no}行：工号格式错误“{employee_id}”，工号须以两位数字开头（前两位为部门代码）"
            )
        points = self._parse_non_negative_int(points_text, line_no, "参与积分")
        tenure = self._parse_non_negative_int(tenure_text, line_no, "在司月数")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
            "department": employee_id[:2],
        }

    @staticmethod
    def _parse_non_negative_int(text, line_no, label):
        try:
            value = int(text)
        except ValueError:
            raise ListImportError(f"第{line_no}行：{label}必须为整数，实际为“{text}”") from None
        if value < 0:
            raise ListImportError(f"第{line_no}行：{label}必须为非负整数，实际为“{text}”")
        return value

    # ------------------------------------------------------------------
    # Statistics and lookup
    # ------------------------------------------------------------------
    def department_headcounts(self):
        counts = Counter(department_of(e) for e in self.employees)
        return dict(sorted(counts.items()))

    def build_summary(self):
        """Return the import summary text (total, department ratios, points statistics)."""
        if not self.employees:
            return "No employee data loaded."
        total = self.total_count
        lines = [
            f"Source file: {self.source_file}",
            f"Imported at: {self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {total}",
            "",
            "Department headcount ratios:",
        ]
        for code, count in self.department_headcounts().items():
            lines.append(f"  Department {code}: {count} ({count / total:.2%})")
        points = [e["score"] for e in self.employees]
        lines += [
            "",
            "Participation points distribution:",
            f"  Maximum: {max(points)}",
            f"  Minimum: {min(points)}",
            f"  Average: {mean(points):.2f}",
        ]
        return "\n".join(lines)

    def preview(self, ascending=True):
        """Return up to 10 employees sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[:PREVIEW_SIZE]

    def query(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        key = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == key:
                return employee
        return None
