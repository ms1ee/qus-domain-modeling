"""Employee list management: import, statistics, preview and query."""

from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeList:
    """Holds the imported employee list and provides summary views."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self.source_file_path = None
        self.imported_at = None
        self._file_utils = FileUtils()

    @property
    def total_count(self):
        return len(self.employees)

    def import_file(self, file_path):
        """Import employees from file. Returns the number of records imported."""
        records = self._file_utils.read_employee_file(file_path)
        self.employees = records
        self.source_file_path = file_path
        self.imported_at = datetime.now()
        return len(records)

    @staticmethod
    def department_of(employee_id):
        return employee_id[:2]

    def _ensure_loaded(self):
        if not self.employees:
            raise ValueError("No employee list has been loaded yet.")

    def statistics(self):
        """Return total people and participation points statistics."""
        self._ensure_loaded()
        scores = [e["score"] for e in self.employees]
        return {
            "total_people": len(scores),
            "max_points": max(scores),
            "min_points": min(scores),
            "average_points": sum(scores) / len(scores),
        }

    def department_headcount(self):
        """Return {department_code: {"headcount": int, "ratio": float}}."""
        self._ensure_loaded()
        counts = {}
        for employee in self.employees:
            code = self.department_of(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        total = len(self.employees)
        return {
            code: {"headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        }

    def preview(self, order="desc"):
        """Top 10 records sorted by length of employment ("asc" or "desc")."""
        if order not in ("asc", "desc"):
            raise ValueError("Order must be 'asc' or 'desc'.")
        self._ensure_loaded()
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ordered[:self.PREVIEW_SIZE]

    def query_by_id(self, employee_id):
        """Precise lookup by employee ID. Returns the employee dict or None."""
        self._ensure_loaded()
        employee_id = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None
