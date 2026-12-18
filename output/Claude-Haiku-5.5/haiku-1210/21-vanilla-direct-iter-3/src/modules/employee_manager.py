"""Employee list management: statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeManager:
    """Holds the imported employee list and provides statistics and lookup."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self._file_utils = FileUtils()
        self._employees = []

    @property
    def employees(self):
        return list(self._employees)

    def has_data(self):
        return bool(self._employees)

    def load(self, path):
        """Import the employee list from a file. Raises ValueError on invalid data."""
        self._employees = self._file_utils.read_employee_file(path)
        return self.employees

    @staticmethod
    def department_of(employee):
        """Department is parsed from the first 2 digits of the employee ID."""
        return str(employee["employee_id"])[:2]

    def statistics(self):
        total = len(self._employees)
        if total == 0:
            return {
                "total": 0,
                "departments": [],
                "score_max": None,
                "score_min": None,
                "score_avg": None,
            }

        counts = Counter(self.department_of(e) for e in self._employees)
        departments = [
            {"department": dept, "headcount": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        ]
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self):
        stats = self.statistics()
        lines = [
            "=== Employee List Summary ===",
            f"Total employees: {stats['total']}",
            "Department headcount ratios:",
        ]
        for dept in stats["departments"]:
            lines.append(
                f"  Department {dept['department']}: {dept['headcount']} "
                f"({dept['ratio'] * 100:.2f}%)"
            )
        lines.append("Participation points distribution:")
        if stats["total"]:
            lines.append(
                f"  Maximum: {stats['score_max']}  Minimum: {stats['score_min']}  "
                f"Average: {stats['score_avg']:.2f}"
            )
        else:
            lines.append("  No data")
        return "\n".join(lines)

    def preview(self, descending=True):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def query(self, employee_id):
        """Precise query by employee ID. Returns a copy of the record or None."""
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None

    @staticmethod
    def format_rows(employees):
        """Format employee records as a text table."""
        lines = [f"{'No.':>4}  {'Name':<12} {'Employee ID':<12} {'Dept':<6} {'Points':>8} {'Tenure(m)':>10}"]
        for index, e in enumerate(employees, start=1):
            lines.append(
                f"{index:>4}  {str(e['name']):<12} {str(e['employee_id']):<12} "
                f"{EmployeeManager.department_of(e):<6} {e['score']:>8} {e['tenure']:>10}"
            )
        return "\n".join(lines)
