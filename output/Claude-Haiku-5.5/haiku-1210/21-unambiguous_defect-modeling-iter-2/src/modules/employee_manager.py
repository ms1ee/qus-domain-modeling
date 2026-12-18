"""Employee list management: import, statistics, preview and query."""

from collections import Counter
from datetime import datetime

from utils.file_utils import EmployeeImportError, FileUtils

PREVIEW_LIMIT = 10


class EmployeeListManager:
    """Holds the imported employee list and provides management operations."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []
        self.source_file = None
        self.imported_at = None

    def has_data(self) -> bool:
        return bool(self.employees)

    @staticmethod
    def department_of(employee_id: str) -> str:
        return employee_id[:2]

    def import_file(self, path: str) -> bool:
        """Import an employee list. Returns True on success, False if terminated."""
        try:
            records = self._file_utils.load_employee_file(path)
        except EmployeeImportError as exc:
            print(str(exc))
            return False
        self.employees = records
        self.source_file = path
        self.imported_at = datetime.now()
        return True

    def statistics(self) -> dict:
        total = len(self.employees)
        if total == 0:
            return {
                "total": 0,
                "departments": [],
                "max_points": 0,
                "min_points": 0,
                "avg_points": 0.0,
            }
        counts = Counter(self.department_of(e["employee_id"]) for e in self.employees)
        departments = [
            (code, counts[code], counts[code] / total) for code in sorted(counts)
        ]
        points = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(points),
            "min_points": min(points),
            "avg_points": sum(points) / total,
        }

    def print_summary(self) -> None:
        if not self.employees:
            print("No employee list loaded.")
            return
        stats = self.statistics()
        print("\n=== Employee List Summary ===")
        print(f"Source file      : {self.source_file}")
        print(f"Imported at      : {self.imported_at.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Total employees  : {stats['total']}")
        print("Department headcount ratios:")
        for code, headcount, proportion in stats["departments"]:
            print(f"  Dept {code}: {headcount} ({proportion * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['max_points']}")
        print(f"  Minimum: {stats['min_points']}")
        print(f"  Average: {stats['avg_points']:.2f}")

    def preview(self, descending: bool = True, limit: int = PREVIEW_LIMIT) -> list:
        """Return and print the top records sorted by length of employment."""
        if not self.employees:
            print("No employee list loaded.")
            return []
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        top = ordered[:limit]
        order_text = "descending" if descending else "ascending"
        print(f"\n=== Preview: top {len(top)} by length of employment ({order_text}) ===")
        self._print_table(top)
        return top

    def find_by_id(self, employee_id: str):
        """Return the employee dict with the given ID, or None."""
        key = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == key:
                return employee
        return None

    def query_and_print(self, employee_id: str) -> None:
        employee = self.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print("\n=== Employee Record ===")
        self._print_table([employee])

    def _print_table(self, records: list) -> None:
        header = f"{'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}"
        print(header)
        print("-" * len(header))
        for index, e in enumerate(records, start=1):
            print(
                f"{index:<5}{e['name']:<14}{e['employee_id']:<14}"
                f"{self.department_of(e['employee_id']):<6}{e['score']:>8}{e['tenure']:>11}"
            )
