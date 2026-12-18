"""Employee list management: import, summary statistics, preview and query."""

import csv
from collections import Counter

from utils.file_utils import FileUtils

FIELD_COUNT = 4
HEADER_MARKERS = {"name", "姓名"}


class EmployeeListError(Exception):
    """Raised when an employee list cannot be imported. The message is in Chinese."""


def format_employee_table(rows, start_index=1):
    """Return a fixed-width text table for a list of employee dicts."""
    header = (f"{'No.':<6}{'Name':<12}{'Employee ID':<14}{'Dept':<6}"
              f"{'Points':<9}{'Tenure(m)':<10}")
    lines = [header, "-" * len(header)]
    for offset, emp in enumerate(rows):
        lines.append(
            f"{start_index + offset:<6}{emp['name']:<12}{emp['employee_id']:<14}"
            f"{emp['employee_id'][:2]:<6}{emp['score']:<9}{emp['tenure']:<10}"
        )
    if not rows:
        lines.append("(no records)")
    return "\n".join(lines)


class EmployeeManager:
    """Holds the imported employee list and provides statistics and queries."""

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    @property
    def employees(self):
        return [dict(e) for e in self._employees]

    # ----------------------------------------------------------- import
    def import_file(self, path):
        """Import employees from a CSV/TXT file. Raises EmployeeListError on failure."""
        if not path:
            raise EmployeeListError("未提供文件路径。")
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeListError(f"文件不存在：{path}")
        except OSError as exc:
            raise EmployeeListError(f"无法读取文件：{exc}")
        employees = self.parse_lines(lines)
        self._employees = employees
        return self.employees

    def parse_lines(self, lines):
        """Parse raw text lines into employee dicts. Raises EmployeeListError on error."""
        employees = []
        seen_ids = set()
        first_row = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            delimiter = "\t" if "\t" in line else ","
            fields = [f.strip() for f in next(csv.reader([line], delimiter=delimiter))]
            if first_row:
                first_row = False
                if fields and fields[0].lower() in HEADER_MARKERS:
                    continue  # header row
            employee = self._parse_fields(fields, line_no, seen_ids)
            seen_ids.add(employee["employee_id"])
            employees.append(employee)
        if not employees:
            raise EmployeeListError("文件中没有有效的员工记录，导入已终止。")
        return employees

    @staticmethod
    def _error(line_no, reason):
        return EmployeeListError(f"第{line_no}行{reason}，导入已终止。")

    def _parse_fields(self, fields, line_no, seen_ids):
        if len(fields) != FIELD_COUNT:
            if len(fields) < FIELD_COUNT:
                raise self._error(line_no, "字段缺失（应包含姓名、工号、参与积分、工龄四个字段）")
            raise self._error(line_no, f"格式错误（应为{FIELD_COUNT}个字段，实际为{len(fields)}个）")
        if not all(fields):
            raise self._error(line_no, "存在缺失字段（字段为空）")
        name, emp_id, score_text, tenure_text = fields
        if not emp_id.isdigit() or len(emp_id) < 2:
            raise self._error(line_no, "工号格式错误（应为数字，且不少于2位）")
        if emp_id in seen_ids:
            raise self._error(line_no, f"工号重复（{emp_id}）")
        try:
            score = int(score_text)
        except ValueError:
            raise self._error(line_no, "参与积分必须为整数")
        if score < 0:
            raise self._error(line_no, "参与积分不能为负数")
        try:
            tenure = int(tenure_text)
        except ValueError:
            raise self._error(line_no, "工龄必须为整数（月）")
        if tenure < 0:
            raise self._error(line_no, "工龄不能为负数")
        return {"name": name, "employee_id": emp_id, "score": score, "tenure": tenure}

    # ----------------------------------------------------------- statistics
    def summary_lines(self):
        """Return summary statistics as a list of text lines."""
        emps = self._employees
        if not emps:
            return ["No employee data loaded."]
        total = len(emps)
        dept_counts = Counter(e["employee_id"][:2] for e in emps)
        lines = [f"Total employees: {total}", "Department headcount ratios:"]
        for dept in sorted(dept_counts):
            cnt = dept_counts[dept]
            lines.append(f"  Dept {dept}: {cnt} ({cnt / total * 100:.2f}%)")
        scores = [e["score"] for e in emps]
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {max(scores)}")
        lines.append(f"  Minimum: {min(scores)}")
        lines.append(f"  Average: {sum(scores) / total:.2f}")
        return lines

    # ----------------------------------------------------------- preview/query
    def preview_by_tenure(self, descending=True, limit=10):
        """Return up to `limit` records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[:limit]]

    def find_by_id(self, employee_id):
        """Return a copy of the employee with the given ID, or None."""
        for emp in self._employees:
            if emp["employee_id"] == str(employee_id).strip():
                return dict(emp)
        return None
