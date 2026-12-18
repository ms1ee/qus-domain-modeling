"""Employee list management: import, statistics, preview and query."""

import statistics
from collections import Counter
from typing import List, Optional

from utils.file_utils import FileUtils


class EmployeeManager:
    """Manages the loaded employee list."""

    PREVIEW_SIZE = 10

    def __init__(self) -> None:
        self.employees: List[dict] = []
        self._file_utils = FileUtils()

    @staticmethod
    def get_department(employee_id: str) -> str:
        """Department is parsed from the first 2 digits of the employee ID."""
        return employee_id[:2]

    def import_file(self, path: str) -> bool:
        """Import an employee list. On error, print a Chinese message and abort."""
        try:
            lines = self._file_utils.read_lines(path)
            records = self._file_utils.parse_employee_lines(lines)
        except (ValueError, OSError) as exc:
            print(f"导入失败：{exc}")
            return False

        self.employees = records
        print(f"成功导入 {len(records)} 条员工记录。")
        self.show_statistics()
        return True

    def show_statistics(self) -> None:
        """Show total headcount, department ratios and points distribution."""
        if not self.employees:
            print("No employee data loaded.")
            return

        total = len(self.employees)
        print(f"\nTotal number of people: {total}")
        print("Department headcount ratios:")
        counts = Counter(self.get_department(e["employee_id"]) for e in self.employees)
        for dept in sorted(counts):
            count = counts[dept]
            print(f"  Department {dept}: {count} ({count / total * 100:.2f}%)")

        scores = [e["score"] for e in self.employees]
        print(
            "Participation points: "
            f"max={max(scores)}, min={min(scores)}, "
            f"average={statistics.fmean(scores):.2f}"
        )

    def preview(self, descending: bool) -> None:
        """Show top 10 records sorted by length of employment."""
        if not self.employees:
            print("No employee data loaded.")
            return

        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        ordered = ordered[: self.PREVIEW_SIZE]
        order_text = "descending" if descending else "ascending"
        print(f"Top {len(ordered)} records by length of employment ({order_text}):")
        self._print_table(ordered)

    def query(self, employee_id: str) -> Optional[dict]:
        """Precise query by employee ID. Prints the result and returns the record."""
        if not self.employees:
            print("No employee data loaded.")
            return None

        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                print("Employee found:")
                self._print_table([employee])
                return employee

        print(f"No employee found with ID '{target}'.")
        return None

    def _print_table(self, records: List[dict]) -> None:
        header = (
            f"{'No.':<5}{'Name':<16}{'Employee ID':<14}"
            f"{'Dept':<7}{'Points':>8}{'Tenure(m)':>11}"
        )
        print(header)
        print("-" * len(header))
        for index, emp in enumerate(records, start=1):
            print(
                f"{index:<5}{emp['name']:<16}{emp['employee_id']:<14}"
                f"{self.get_department(emp['employee_id']):<7}"
                f"{emp['score']:>8}{emp['tenure']:>11}"
            )
