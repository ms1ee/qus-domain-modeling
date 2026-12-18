"""Employee list management: statistics, preview and query."""

from utils.file_utils import FileUtils


class EmployeeManager:
    """Holds the imported employee list and provides statistics and queries."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self.file_utils = FileUtils()

    def load_from_file(self, path):
        """Import employees from file. Raises EmployeeFormatError on failure."""
        employees = self.file_utils.parse_employee_file(path)
        self.employees = employees
        return len(employees)

    def has_data(self):
        return bool(self.employees)

    def statistics(self):
        total = len(self.employees)
        dept_counts = {}
        for emp in self.employees:
            dept_counts[emp["department"]] = dept_counts.get(emp["department"], 0) + 1
        dept_ratios = {dept: count / total for dept, count in sorted(dept_counts.items())}

        scores = [emp["score"] for emp in self.employees]
        return {
            "total": total,
            "department_counts": dict(sorted(dept_counts.items())),
            "department_ratios": dept_ratios,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / total) if total else 0.0,
        }

    def preview(self, descending=False):
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=descending)
        return ordered[:self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None
