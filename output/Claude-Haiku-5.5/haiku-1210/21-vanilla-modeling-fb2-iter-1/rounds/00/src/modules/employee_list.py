"""Employee list management: import, summary statistics, preview and query."""

import os
from datetime import datetime

from utils.file_utils import EmployeeImportError, FileUtils
from utils.text_utils import format_table


class EmployeeListManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []
        self.source_file = None
        self.imported_at = None

    @property
    def employees(self):
        return list(self._employees)

    def has_data(self):
        return bool(self._employees)

    def import_file(self, path):
        """Import an employee list file. Returns True on success."""
        try:
            employees = self._file_utils.parse_employee_file(path)
        except EmployeeImportError as error:
            print(f"导入失败：{error}")
            return False
        self._employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        print(f"成功导入 {len(employees)} 条员工记录。")
        return True

    @staticmethod
    def department_of(employee_id):
        return employee_id[:2]

    def department_ratios(self):
        """Return {department code: (headcount, proportion)}."""
        total = len(self._employees)
        counts = {}
        for emp in self._employees:
            code = self.department_of(emp["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        return {
            code: (count, count / total if total else 0.0)
            for code, count in sorted(counts.items())
        }

    def points_stats(self):
        """Return (max, min, average) of participation points."""
        if not self._employees:
            return 0, 0, 0.0
        scores = [emp["score"] for emp in self._employees]
        return max(scores), min(scores), sum(scores) / len(scores)

    def print_summary(self):
        if not self._employees:
            print("No employee data imported.")
            return
        print("=== Employee List Summary ===")
        print(f"Source file: {self.source_file}")
        print(f"Imported at: {self.imported_at:%Y-%m-%d %H:%M:%S}")
        print(f"Total employees: {len(self._employees)}")
        print("Department headcount ratios:")
        for code, (count, ratio) in self.department_ratios().items():
            print(f"  Dept {code}: {count} ({ratio:.2%})")
        max_score, min_score, avg_score = self.points_stats()
        print(
            f"Participation points - max: {max_score}, min: {min_score}, average: {avg_score:.2f}"
        )

    def preview(self, ascending=False):
        """Print and return the top 10 records sorted by length of employment."""
        if not self._employees:
            print("No employee data imported.")
            return []
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=not ascending)
        top = ordered[: self.PREVIEW_SIZE]
        order_label = "ascending" if ascending else "descending"
        print(f"=== Preview: top {len(top)} records by tenure ({order_label}) ===")
        rows = [
            [i, e["name"], e["employee_id"], e["score"], e["tenure"]]
            for i, e in enumerate(top, start=1)
        ]
        print(format_table(["#", "Name", "Employee ID", "Points", "Tenure (months)"], rows))
        return top

    def query(self, employee_id):
        """Return the employee dict with the given ID, or None."""
        for emp in self._employees:
            if emp["employee_id"] == employee_id:
                return dict(emp)
        return None
