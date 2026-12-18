"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils

PREVIEW_LIMIT = 10
HEADER_NAMES = ("name", "姓名")
DELIMITERS = (",", ";", "\t")


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported."""


def _is_non_negative_int(text):
    return re.fullmatch(r"\d+", text) is not None


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._employees = []

    @property
    def employees(self):
        """Return a copy of the employee list."""
        return [dict(emp) for emp in self._employees]

    def has_data(self):
        return bool(self._employees)

    def import_file(self, path):
        """Import an employee CSV/text file.

        On any format error an EmployeeImportError with a Chinese message is
        raised and the previously loaded data is kept unchanged.
        """
        path = path.strip().strip('"')
        if not self._file_utils.file_exists(path):
            raise EmployeeImportError(f"导入失败：文件不存在：{path}")
        try:
            text = self._file_utils.read_text(path)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件：{exc}") from exc
        self._employees = self.parse_text(text)
        return self.employees

    def parse_text(self, text):
        """Parse employee records from text.

        Each line: name, employee ID, participation points (non-negative
        integer), length of employment in months (non-negative integer).
        An optional header line starting with 'name' or '姓名' is skipped.
        """
        employees = []
        seen_ids = set()
        first_row = True
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip().lstrip("\ufeff").strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_row:
                first_row = False
                if fields and fields[0].lower() in HEADER_NAMES:
                    continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"导入失败：第 {line_no} 行格式错误，应包含4个字段"
                    f"（姓名、员工编号、参与积分、工龄（月））。"
                    f"实际为 {len(fields)} 个字段。"
                )
            name, emp_id, score_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"导入失败：第 {line_no} 行缺少姓名字段。")
            if not emp_id:
                raise EmployeeImportError(f"导入失败：第 {line_no} 行缺少员工编号字段。")
            if len(emp_id) < 2:
                raise EmployeeImportError(
                    f"导入失败：第 {line_no} 行员工编号长度不足（至少2位，用于解析部门）。"
                )
            if emp_id in seen_ids:
                raise EmployeeImportError(
                    f"导入失败：第 {line_no} 行员工编号 {emp_id} 重复。"
                )
            if not score_text:
                raise EmployeeImportError(f"导入失败：第 {line_no} 行缺少参与积分字段。")
            if not _is_non_negative_int(score_text):
                raise EmployeeImportError(
                    f"导入失败：第 {line_no} 行参与积分必须为非负整数，实际为 '{score_text}'。"
                )
            if not tenure_text:
                raise EmployeeImportError(
                    f"导入失败：第 {line_no} 行缺少工龄（月）字段。"
                )
            if not _is_non_negative_int(tenure_text):
                raise EmployeeImportError(
                    f"导入失败：第 {line_no} 行工龄（月）必须为非负整数，实际为 '{tenure_text}'。"
                )

            seen_ids.add(emp_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": emp_id,
                    "score": int(score_text),
                    "tenure": int(tenure_text),
                }
            )

        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工数据。")
        return employees

    @staticmethod
    def _split_fields(line):
        for delimiter in DELIMITERS:
            if delimiter in line:
                return [part.strip() for part in line.split(delimiter)]
        return line.split()

    def compute_statistics(self):
        """Return summary statistics, or None if no data is loaded."""
        if not self._employees:
            return None
        total = len(self._employees)
        dept_counts = Counter(emp["employee_id"][:2] for emp in self._employees)
        scores = [emp["score"] for emp in self._employees]
        return {
            "total": total,
            "department_counts": dict(sorted(dept_counts.items())),
            "department_ratios": {
                dept: count / total * 100 for dept, count in sorted(dept_counts.items())
            },
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self):
        """Return a printable statistics summary, or a message if empty."""
        stats = self.compute_statistics()
        if stats is None:
            return "No employee data loaded."
        lines = [
            f"Total employees: {stats['total']}",
            "Department headcount ratios (department = first 2 digits of employee ID):",
        ]
        for dept, count in stats["department_counts"].items():
            ratio = stats["department_ratios"][dept]
            lines.append(f"  Dept {dept}: {count} ({ratio:.2f}%)")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {stats['score_max']}")
        lines.append(f"  Minimum: {stats['score_min']}")
        lines.append(f"  Average: {stats['score_avg']:.2f}")
        return "\n".join(lines)

    def preview(self, descending=False, limit=PREVIEW_LIMIT):
        """Return up to `limit` records sorted by length of employment."""
        ordered = sorted(
            self._employees, key=lambda emp: emp["tenure"], reverse=descending
        )
        return [dict(emp) for emp in ordered[:limit]]

    def query_by_id(self, employee_id):
        """Return the record with the exact employee ID, or None."""
        target = employee_id.strip()
        for emp in self._employees:
            if emp["employee_id"] == target:
                return dict(emp)
        return None
