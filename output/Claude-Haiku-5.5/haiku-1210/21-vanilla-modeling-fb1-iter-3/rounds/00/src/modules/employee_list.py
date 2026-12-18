"""Employee list management: import, statistics, preview, and query."""

import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeList:
    """Holds the imported employee list and provides analysis helpers."""

    PREVIEW_LIMIT = 10

    def __init__(self):
        self.source_file_path = None
        self.imported_at = None
        self.employees = []
        self._file_utils = FileUtils()

    @property
    def is_loaded(self):
        return bool(self.employees)

    @property
    def total_count(self):
        return len(self.employees)

    @property
    def max_points(self):
        return max(e["score"] for e in self.employees) if self.employees else 0

    @property
    def min_points(self):
        return min(e["score"] for e in self.employees) if self.employees else 0

    @property
    def average_points(self):
        if not self.employees:
            return 0.0
        return sum(e["score"] for e in self.employees) / len(self.employees)

    @staticmethod
    def department_code(employee):
        """Department code is parsed from the first 2 digits of the employee ID."""
        return str(employee["employee_id"])[:2]

    def import_file(self, path):
        """Import the employee list. Raises EmployeeFileFormatError on failure.

        The current list is replaced only if the import succeeds.
        Returns the number of imported employees.
        """
        employees = self._file_utils.read_employee_file(path)
        self.employees = employees
        self.source_file_path = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(employees)

    def department_stats(self):
        """Return {department code: {"headcount": int, "ratio": float}} sorted by code."""
        counts = Counter(self.department_code(e) for e in self.employees)
        total = len(self.employees)
        stats = {}
        for code in sorted(counts):
            stats[code] = {
                "headcount": counts[code],
                "ratio": counts[code] / total if total else 0.0,
            }
        return stats

    def summary_lines(self):
        """Human-readable summary statistics (Chinese)."""
        lines = [
            "—— 名单统计信息 ——",
            f"员工总人数：{self.total_count}",
            "部门人数及占比（部门由工号前两位确定）：",
        ]
        for code, data in self.department_stats().items():
            lines.append(f"  部门 {code}：{data['headcount']} 人（占比 {data['ratio']:.2%}）")
        lines.append(
            f"参与积分 最高：{self.max_points}  最低：{self.min_points}  平均：{self.average_points:.2f}"
        )
        return lines

    def preview(self, descending=False, limit=None):
        """Top records sorted by length of employment (ascending by default)."""
        size = self.PREVIEW_LIMIT if limit is None else limit
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:size]

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
