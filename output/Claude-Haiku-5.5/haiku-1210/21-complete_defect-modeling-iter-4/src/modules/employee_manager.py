"""Employee list management: import, statistics, preview and query."""

import os
import statistics
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_LIMIT = 10

    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []
        self.source_file = ""
        self.imported_at = None

    def import_file(self, path):
        """Import an employee list file. Returns a copy of the imported records."""
        employees = self.file_utils.read_employee_file(path)
        self.employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return list(employees)

    def is_loaded(self):
        return bool(self.employees)

    @staticmethod
    def get_department(employee_id):
        """Department code is the first 2 digits of the employee ID."""
        return employee_id[:2]

    def department_stats(self):
        """Return {department code: (headcount, headcount ratio)}."""
        self._require_loaded()
        total = len(self.employees)
        counts = {}
        for emp in self.employees:
            code = self.get_department(emp["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        return {code: (count, count / total) for code, count in sorted(counts.items())}

    def points_stats(self):
        """Return (maximum, minimum, average) participation points."""
        self._require_loaded()
        scores = [emp["score"] for emp in self.employees]
        return max(scores), min(scores), statistics.fmean(scores)

    def summary_text(self):
        """Build the summary statistics as text."""
        self._require_loaded()
        lines = [
            "=== Employee List Summary ===",
            f"Source file: {self.source_file}",
            f"Imported at: {self.imported_at.strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total employees: {len(self.employees)}",
            "Department headcount ratios:",
        ]
        for code, (count, ratio) in self.department_stats().items():
            lines.append(f"  Department {code}: {count} ({ratio * 100:.2f}%)")
        maximum, minimum, average = self.points_stats()
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {maximum}")
        lines.append(f"  Minimum: {minimum}")
        lines.append(f"  Average: {average:.2f}")
        return "\n".join(lines)

    def print_summary(self):
        print(self.summary_text())

    def preview(self, descending=True):
        """Return top 10 records sorted by length of employment."""
        self._require_loaded()
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_LIMIT]

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        self._require_loaded()
        target = employee_id.strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    @staticmethod
    def format_row(index, emp):
        dept = EmployeeManager.get_department(emp["employee_id"])
        return (
            f"{index:<6}{emp['name']:<14}{emp['employee_id']:<14}"
            f"{dept:<8}{emp['score']:<10}{emp['tenure']}"
        )

    @staticmethod
    def row_header():
        return f"{'No.':<6}{'Name':<14}{'Employee ID':<14}{'Dept':<8}{'Points':<10}Tenure(months)"

    def _require_loaded(self):
        if not self.employees:
            raise ValueError("尚未导入员工名单")
