"""Employee list management: import, statistics, preview, and query."""

from collections import Counter

from utils.file_utils import FileUtils, EmployeeImportError


class EmployeeManager:
    """Holds the employee list and provides management functions."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    def import_file(self, path):
        """Import an employee list. Raises EmployeeImportError on failure."""
        self.employees = self._file_utils.read_employee_file(path)
        return len(self.employees)

    @staticmethod
    def department_of(employee_id):
        return str(employee_id)[:2]

    def department_counts(self):
        return Counter(self.department_of(e["employee_id"]) for e in self.employees)

    def score_stats(self):
        if not self.employees:
            return None
        scores = [e["score"] for e in self.employees]
        return {
            "max": max(scores),
            "min": min(scores),
            "avg": sum(scores) / len(scores),
        }

    def print_summary(self):
        if not self.employees:
            print("No employee data loaded.")
            return
        total = len(self.employees)
        print("\n=== Employee List Summary ===")
        print(f"Total employees: {total}")
        print("Department headcount ratios:")
        for dept, count in sorted(self.department_counts().items()):
            print(f"  Dept {dept}: {count} ({count / total:.2%})")
        stats = self.score_stats()
        print("Participation points distribution:")
        print(f"  Max: {stats['max']}")
        print(f"  Min: {stats['min']}")
        print(f"  Average: {stats['avg']:.2f}")

    def preview(self, order="desc"):
        """Top 10 records sorted by length of employment."""
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(
            self.employees,
            key=lambda e: e["tenure"],
            reverse=(order == "desc"),
        )
        return ordered[: self.PREVIEW_SIZE]

    def print_preview(self, order="desc"):
        if not self.employees:
            print("No employee data loaded.")
            return
        label = "ascending" if order == "asc" else "descending"
        print(f"\n=== Preview: top {self.PREVIEW_SIZE} by tenure ({label}) ===")
        for index, emp in enumerate(self.preview(order), 1):
            print(
                f"{index:2d}. {emp['name']} | ID: {emp['employee_id']} | "
                f"Points: {emp['score']} | Tenure: {emp['tenure']} months"
            )

    def query_by_id(self, employee_id):
        for emp in self.employees:
            if emp["employee_id"] == str(employee_id).strip():
                return emp
        return None
