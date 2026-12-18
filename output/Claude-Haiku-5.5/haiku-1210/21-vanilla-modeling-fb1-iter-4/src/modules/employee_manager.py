"""Employee list management: import, statistics, preview and query."""

import os
import re
from datetime import datetime

from utils.file_utils import FileUtils


_SPLIT_PATTERN = re.compile(r"[,\t;，；]")
_INT_PATTERN = re.compile(r"[+-]?\d+")


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported. The message is in Chinese."""


class EmployeeManager:
    """Manages the loaded employee list.

    Each employee is represented as a dict with the keys:
        name, employee_id, score (participation points), tenure (months),
        department (first 2 digits of employee_id).
    """

    PREVIEW_SIZE = 10

    def __init__(self):
        self.source_file_path = None
        self.imported_at = None
        self._employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import an employee CSV/text file. Returns the number of imported employees."""
        path = (path or "").strip().strip('"').strip("'")
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"导入失败：文件不存在（{path}）。导入已终止。")
        try:
            lines = self._file_utils.read_lines(path)
        except OSError as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件（{exc}）。导入已终止。") from exc

        employees = self._parse_lines(lines)
        self._employees = employees
        self.source_file_path = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(employees)

    def _parse_lines(self, lines):
        rows = [(num, line.strip()) for num, line in enumerate(lines, 1) if line.strip()]
        if rows and self._is_header(rows[0][1]):
            rows = rows[1:]
        if not rows:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。导入已终止。")

        employees = []
        seen_ids = set()
        for line_no, text in rows:
            employee = self._parse_row(line_no, text)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行的工号 {employee['employee_id']} 重复。导入已终止。"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)
        return employees

    @staticmethod
    def _split(text):
        return [field.strip() for field in _SPLIT_PATTERN.split(text)]

    def _is_header(self, text):
        """A first line is treated as a header if its numeric fields are non-numeric and the ID has no digits."""
        fields = self._split(text)
        if len(fields) < 4:
            return False
        return (
            not _INT_PATTERN.fullmatch(fields[2])
            and not _INT_PATTERN.fullmatch(fields[3])
            and not any(ch.isdigit() for ch in fields[1])
        )

    def _parse_row(self, line_no, text):
        fields = self._split(text)
        if len(fields) < 4:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行格式错误，字段缺失（当前{len(fields)}个字段，"
                "需要4个字段：姓名、工号、参与积分、在职月数）。导入已终止。"
            )
        if len(fields) > 4:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行格式错误，字段数量过多（当前{len(fields)}个字段，"
                "需要4个字段）。导入已终止。"
            )

        name, employee_id, points_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"导入失败：第{line_no}行姓名为空。导入已终止。")
        if not employee_id:
            raise EmployeeImportError(f"导入失败：第{line_no}行工号为空。导入已终止。")
        if len(employee_id) < 2:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行工号长度不足，无法解析部门编码。导入已终止。"
            )
        if not _INT_PATTERN.fullmatch(points_text):
            raise EmployeeImportError(
                f"导入失败：第{line_no}行参与积分必须为整数（当前值：{points_text}）。导入已终止。"
            )
        if not _INT_PATTERN.fullmatch(tenure_text):
            raise EmployeeImportError(
                f"导入失败：第{line_no}行在职月数必须为整数（当前值：{tenure_text}）。导入已终止。"
            )

        points = int(points_text)
        tenure = int(tenure_text)
        if points < 0 or tenure < 0:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行参与积分和在职月数不能为负数。导入已终止。"
            )

        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
            "department": employee_id[:2],
        }

    # ------------------------------------------------------------- accessors
    def is_loaded(self):
        return bool(self._employees)

    def get_employees(self):
        """Return a shallow copy of the employee list."""
        return list(self._employees)

    # ------------------------------------------------------------- statistics
    def get_summary(self):
        """Return summary statistics as a dict."""
        total = len(self._employees)
        if total == 0:
            return {"total": 0, "departments": [], "points_max": 0, "points_min": 0, "points_avg": 0.0}

        counts = {}
        for employee in self._employees:
            counts[employee["department"]] = counts.get(employee["department"], 0) + 1
        departments = [
            {"code": code, "headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        ]
        points = [employee["score"] for employee in self._employees]
        return {
            "total": total,
            "departments": departments,
            "points_max": max(points),
            "points_min": min(points),
            "points_avg": sum(points) / total,
        }

    def format_summary(self):
        """Return a human-readable summary text."""
        if not self._employees:
            return "No employee data loaded."
        summary = self.get_summary()
        lines = [
            "=== Employee List Summary ===",
            f"Source file: {self.source_file_path}",
            f"Imported at: {self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {summary['total']}",
            "",
            "Department headcount ratios (first 2 digits of employee ID):",
        ]
        for dept in summary["departments"]:
            lines.append(
                f"  Dept {dept['code']}: {dept['headcount']} person(s), ratio {dept['ratio'] * 100:.2f}%"
            )
        lines.extend([
            "",
            "Participation points distribution:",
            f"  Maximum: {summary['points_max']}",
            f"  Minimum: {summary['points_min']}",
            f"  Average: {summary['points_avg']:.2f}",
        ])
        return "\n".join(lines)

    # ---------------------------------------------------------- preview/query
    def preview(self, ascending=False):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[: self.PREVIEW_SIZE]

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = (employee_id or "").strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None

    @staticmethod
    def format_records(records):
        """Format employee records as a numbered table."""
        if not records:
            return "No records to display."
        lines = [f"{'No.':<5}{'Name':<16}{'Employee ID':<16}{'Dept':<8}{'Points':<10}{'Tenure(months)':<15}"]
        for index, employee in enumerate(records, 1):
            lines.append(
                f"{index:<5}{employee['name']:<16}{employee['employee_id']:<16}"
                f"{employee['department']:<8}{employee['score']:<10}{employee['tenure']:<15}"
            )
        return "\n".join(lines)
