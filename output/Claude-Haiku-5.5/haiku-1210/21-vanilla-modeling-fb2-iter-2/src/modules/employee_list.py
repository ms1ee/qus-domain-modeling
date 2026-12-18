"""Employee list import, statistics, preview and query."""
import os
import re
from collections import Counter

from utils.file_utils import FileUtils

HEADER_NAMES = {"name", "姓名", "employee name"}
PREVIEW_LIMIT = 10
INT_PATTERN = re.compile(r"^[+-]?\d+$")
EMPLOYEE_TABLE_HEADER = (
    f"{'No.':>4}  {'Name':<14}{'Employee ID':<13}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}"
)


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported. The message is in Chinese."""


def department_code(employee_id):
    """Department code = first 2 digits of the employee ID."""
    return str(employee_id)[:2]


def format_employee_row(index, employee):
    """Format one employee as a fixed-width table row."""
    return (
        f"{index:>4}  {employee['name']:<14}{employee['employee_id']:<13}"
        f"{department_code(employee['employee_id']):<6}"
        f"{employee['score']:>8}{employee['tenure']:>11}"
    )


class EmployeeListManager:
    """Holds the imported employee list and provides statistics and queries."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._employees = []
        self._source_file = None

    @property
    def employees(self):
        return list(self._employees)

    @property
    def source_file(self):
        return self._source_file

    def is_loaded(self):
        return bool(self._employees)

    def import_file(self, path):
        """Import a CSV/TXT employee file.

        Fields per line: name, employee ID, participation points (integer),
        length of employment in months (integer). Any error raises
        EmployeeImportError with a Chinese message and leaves the current
        list unchanged.
        """
        path = path.strip().strip('"').strip("'")
        if not path:
            raise EmployeeImportError("未指定文件路径，导入终止。")
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}，导入终止。")
        try:
            lines = self._file_utils.read_text_lines(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"无法读取文件（{exc}），导入终止。") from exc

        employees = self.parse_lines(lines)
        self._employees = employees
        self._source_file = path
        return self.employees

    def parse_lines(self, lines):
        """Parse raw text lines into employee dictionaries."""
        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            delimiter = "\t" if "\t" in text else ","
            parts = [part.strip() for part in text.split(delimiter)]
            if first_record:
                first_record = False
                if parts and parts[0].lower() in HEADER_NAMES:
                    continue  # header line
            while len(parts) > 4 and parts[-1] == "":
                parts.pop()
            if len(parts) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行字段缺失：应包含 姓名、工号、参与积分、工龄（月）四个字段，"
                    f"实际仅有 {len(parts)} 个字段。"
                )
            if len(parts) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行字段数量错误：应仅包含四个字段，实际有 {len(parts)} 个字段。"
                )
            name, employee_id, points_text, tenure_text = parts
            if not name:
                raise EmployeeImportError(f"第{line_no}行姓名为空，导入终止。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行工号为空，导入终止。")
            if len(employee_id) < 2:
                raise EmployeeImportError(f"第{line_no}行工号长度不足2位，无法解析部门代码，导入终止。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号 {employee_id} 重复，导入终止。")
            points = self._parse_int(points_text, line_no, "参与积分")
            tenure = self._parse_int(tenure_text, line_no, "工龄（月）")
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行工龄（月）必须为非负整数，导入终止。")
            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })
        if not employees:
            raise EmployeeImportError("文件为空或没有有效记录，导入终止。")
        return employees

    @staticmethod
    def _parse_int(text, line_no, field_label):
        if not INT_PATTERN.match(text):
            raise EmployeeImportError(f"第{line_no}行{field_label}必须为整数（当前值：'{text}'），导入终止。")
        return int(text)

    def build_summary(self):
        """Return summary statistics, or None if no list is loaded."""
        if not self._employees:
            return None
        total = len(self._employees)
        counts = Counter(department_code(e["employee_id"]) for e in self._employees)
        departments = [(code, count, count / total) for code, count in sorted(counts.items())]
        points = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(points),
            "min_points": min(points),
            "avg_points": sum(points) / total,
        }

    def format_summary(self):
        summary = self.build_summary()
        if summary is None:
            return "No employee list loaded."
        lines = [
            f"Total employees: {summary['total']}",
            "Department headcount ratios (first 2 digits of employee ID):",
        ]
        for code, count, ratio in summary["departments"]:
            lines.append(f"  Dept {code}: {count} ({ratio * 100:.2f}%)")
        lines.append(
            f"Participation points - max: {summary['max_points']}, "
            f"min: {summary['min_points']}, average: {summary['avg_points']:.2f}"
        )
        return "\n".join(lines)

    def preview(self, descending=False):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:PREVIEW_LIMIT]

    def find_by_id(self, employee_id):
        """Exact match on employee ID; returns a copy of the record or None."""
        key = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == key:
                return dict(employee)
        return None
