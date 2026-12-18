"""Employee list import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils

PREVIEW_LIMIT = 10


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []

    @property
    def employees(self):
        return list(self._employees)

    def has_data(self):
        return bool(self._employees)

    def import_file(self, path):
        """Import an employee file, print summary statistics, and return the list.

        Raises ValueError with a Chinese message if the file is invalid.
        """
        employees = self._file_utils.read_employee_file(path)
        self._employees = employees
        self.print_summary()
        return list(employees)

    def statistics(self):
        """Return summary statistics as a dict, or None if no data is loaded."""
        total = len(self._employees)
        if total == 0:
            return None
        counts = Counter(e["employee_id"][:2] for e in self._employees)
        departments = {dept: (count, count / total) for dept, count in sorted(counts.items())}
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_summary(self):
        stats = self.statistics()
        if stats is None:
            print("No employee data loaded.")
            return
        print("=" * 60)
        print("Employee List Summary")
        print("=" * 60)
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept, (count, ratio) in stats["departments"].items():
            print(f"  Dept {dept}: {count} ({ratio * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")
        print("=" * 60)

    def preview(self, order="desc", limit=PREVIEW_LIMIT):
        """Print and return up to 10 records sorted by length of employment."""
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        selected = ordered[:limit]
        label = "ascending" if order == "asc" else "descending"
        print(f"Top {len(selected)} records by length of employment ({label}):")
        self._print_table(selected)
        return [dict(e) for e in selected]

    def query(self, employee_id):
        """Return the employee dict with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None

    @staticmethod
    def _print_table(records):
        print(f"  {'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':<9}{'Tenure(m)':<10}")
        for record in records:
            print(
                f"  {str(record['name']):<16}{str(record['employee_id']):<14}"
                f"{record['employee_id'][:2]:<6}{str(record['score']):<9}{str(record['tenure']):<10}"
            )
