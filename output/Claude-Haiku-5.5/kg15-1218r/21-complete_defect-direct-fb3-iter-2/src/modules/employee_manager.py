"""Employee list management: import, statistics, preview and query."""

from utils.file_utils import FileUtils
from utils.formatter import format_table


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self._file_utils = FileUtils()
        self.employees = []

    @staticmethod
    def department_of(employee_id):
        """Department is parsed from the first 2 characters of the employee ID."""
        return employee_id[:2]

    def import_file(self, path):
        """Import the employee list from a file. Returns the number of records.

        Raises EmployeeImportError if the file is invalid.
        """
        self.employees = self._file_utils.read_employee_file(path)
        return len(self.employees)

    def has_data(self):
        return bool(self.employees)

    def get_summary(self):
        """Return summary statistics as a dict, or None if no data is loaded."""
        total = len(self.employees)
        if total == 0:
            return None

        counts = {}
        for emp in self.employees:
            dept = self.department_of(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        departments = {
            dept: {"count": counts[dept], "ratio": counts[dept] / total}
            for dept in sorted(counts)
        }

        scores = [emp["score"] for emp in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_summary(self):
        summary = self.get_summary()
        if summary is None:
            print("尚未导入员工名单。")
            return
        print("\n===== Employee List Summary =====")
        print(f"Total employees: {summary['total']}")
        print("Department headcount ratio:")
        rows = [
            (dept, info["count"], f"{info['ratio'] * 100:.2f}%")
            for dept, info in summary["departments"].items()
        ]
        print(format_table(["Dept", "Headcount", "Ratio"], rows))
        print(
            "Participation points - "
            f"Max: {summary['score_max']}, "
            f"Min: {summary['score_min']}, "
            f"Avg: {summary['score_avg']:.2f}"
        )
        print("=================================")

    def get_preview(self, descending=True):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def print_preview(self, descending=True):
        if not self.employees:
            print("尚未导入员工名单。")
            return
        records = self.get_preview(descending)
        order = "descending" if descending else "ascending"
        print(f"Top {len(records)} records by length of employment ({order}):")
        rows = [
            (
                index,
                emp["name"],
                emp["employee_id"],
                self.department_of(emp["employee_id"]),
                emp["score"],
                emp["tenure"],
            )
            for index, emp in enumerate(records, start=1)
        ]
        print(
            format_table(
                ["No.", "Name", "Employee ID", "Dept", "Points", "Tenure(months)"], rows
            )
        )

    def query_by_id(self, employee_id):
        """Return the employee dict with the exact employee ID, or None."""
        key = employee_id.strip()
        for emp in self.employees:
            if emp["employee_id"] == key:
                return emp
        return None
