"""Employee list import, statistics, preview and query."""

import statistics
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils, EmployeeImportError  # noqa: F401

PREVIEW_SIZE = 10


def get_department_code(employee):
    """Department code is the first 2 characters of the employee ID."""
    return employee["employee_id"][:2]


def format_employee_row(index, employee):
    """Format one employee record as a single display line."""
    return (
        f"  {index:>3}. 姓名/Name: {employee['name']} | "
        f"工号/ID: {employee['employee_id']} | "
        f"部门/Dept: {get_department_code(employee)} | "
        f"积分/Points: {employee['score']} | "
        f"在职/Tenure(months): {employee['tenure']}"
    )


class EmployeeManager:
    """Holds the imported employee list and provides read-only views of it."""

    def __init__(self):
        self._file_utils = FileUtils()
        self._employees = []
        self._source_file = None
        self._imported_at = None

    @property
    def employees(self):
        return list(self._employees)

    @property
    def source_file(self):
        return self._source_file

    @property
    def imported_at(self):
        return self._imported_at

    def has_employees(self):
        return bool(self._employees)

    def import_file(self, path):
        """Import a CSV/text employee list. Raises EmployeeImportError on failure."""
        employees = self._file_utils.read_employee_file(path)
        self._employees = employees
        self._source_file = path
        self._imported_at = datetime.now()
        return len(employees)

    def get_summary(self):
        """Return summary statistics as a dict, or None when no list is loaded."""
        total = len(self._employees)
        if total == 0:
            return None
        counts = Counter(get_department_code(e) for e in self._employees)
        departments = [
            (code, count, count / total) for code, count in sorted(counts.items())
        ]
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "points_max": max(scores),
            "points_min": min(scores),
            "points_avg": statistics.fmean(scores),
        }

    def get_summary_lines(self):
        summary = self.get_summary()
        if summary is None:
            return []
        lines = [
            "----- 名单统计 (Summary Statistics) -----",
            f"源文件/Source: {self._source_file}",
            f"导入时间/Imported at: {self._imported_at.strftime('%Y-%m-%d %H:%M:%S')}",
            f"总人数/Total people: {summary['total']}",
            "部门人数占比/Department headcount ratio:",
        ]
        for code, count, ratio in summary["departments"]:
            lines.append(f"  部门 {code}: {count} 人 ({ratio * 100:.2f}%)")
        lines.append("参与积分分布/Participation points distribution:")
        lines.append(f"  最大值/Max: {summary['points_max']}")
        lines.append(f"  最小值/Min: {summary['points_min']}")
        lines.append(f"  平均值/Average: {summary['points_avg']:.2f}")
        return lines

    def preview(self, descending=True):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[:PREVIEW_SIZE]]

    def find_by_id(self, employee_id):
        """Precise lookup by employee ID. Returns a copy of the record or None."""
        key = (employee_id or "").strip()
        if not key:
            return None
        for employee in self._employees:
            if employee["employee_id"] == key:
                return dict(employee)
        return None
