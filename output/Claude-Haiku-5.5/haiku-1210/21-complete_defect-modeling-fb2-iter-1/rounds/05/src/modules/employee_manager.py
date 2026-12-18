from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeManager:
    """Manages the imported employee list: statistics, preview and query."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self.source_file = None
        self.imported_at = None
        self.file_utils = FileUtils()

    def import_file(self, path):
        """Import an employee list. Raises EmployeeImportError on failure.

        Returns the number of imported employees.
        """
        employees = self.file_utils.read_employee_file(path)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return len(employees)

    @staticmethod
    def department_code(employee_id):
        """Department code is parsed from the first 2 digits of the employee ID."""
        return employee_id[:2]

    def department_stats(self):
        """Return department headcount and proportion, sorted by department code."""
        counts = {}
        for employee in self.employees:
            code = self.department_code(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        total = len(self.employees)
        return [
            {
                "code": code,
                "headcount": counts[code],
                "proportion": counts[code] / total if total else 0.0,
            }
            for code in sorted(counts)
        ]

    def points_summary(self):
        """Return total count and points max/min/average, or None if empty."""
        if not self.employees:
            return None
        scores = [employee["score"] for employee in self.employees]
        total = len(scores)
        return {
            "total_people": total,
            "max_points": max(scores),
            "min_points": min(scores),
            "average_points": sum(scores) / total,
        }

    def preview(self, ascending=True):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[:self.PREVIEW_SIZE]

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = (employee_id or "").strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None

    def print_summary(self):
        summary = self.points_summary()
        if summary is None:
            print("No employee data available.")
            return
        print("\n========== Summary Statistics ==========")
        print(f"Total number of people: {summary['total_people']}")
        print("Department headcount ratios:")
        for stat in self.department_stats():
            print(f"  Department {stat['code']}: {stat['headcount']} people "
                  f"({stat['proportion'] * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {summary['max_points']}")
        print(f"  Minimum: {summary['min_points']}")
        print(f"  Average: {summary['average_points']:.2f}")

    def print_preview(self, ascending=True):
        order = "ascending" if ascending else "descending"
        records = self.preview(ascending)
        print(f"\nTop {self.PREVIEW_SIZE} records sorted by length of employment ({order}):")
        self.print_employee_table(records)

    @staticmethod
    def print_employee_table(records):
        print(f"{'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<7}{'Points':<9}{'Tenure(mo)':<11}")
        for index, employee in enumerate(records, start=1):
            print(f"{index:<5}{employee['name']:<14}{employee['employee_id']:<14}"
                  f"{EmployeeManager.department_code(employee['employee_id']):<7}"
                  f"{employee['score']:<9}{employee['tenure']:<11}")
