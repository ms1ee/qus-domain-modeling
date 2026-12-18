"""Employee list management: statistics, preview, and query."""

from collections import Counter

from utils.file_utils import FileUtils, get_department


class EmployeeManager:
    """Holds the imported employee list and provides statistics, preview and lookup."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self._employees = []

    @property
    def employees(self):
        """Return a shallow copy of the employee list."""
        return list(self._employees)

    def has_data(self):
        return bool(self._employees)

    def load_file(self, path):
        """Import an employee file. Raises EmployeeFileError on failure. Returns number of records."""
        employees = FileUtils().load_employee_file(path)
        self._employees = employees
        return len(employees)

    def statistics(self):
        """Return summary statistics as a dict."""
        total = len(self._employees)
        if total == 0:
            return {"total": 0, "departments": [], "score_max": 0,
                    "score_min": 0, "score_avg": 0.0}
        counts = Counter(get_department(emp["employee_id"]) for emp in self._employees)
        departments = [(dept, counts[dept], counts[dept] / total) for dept in sorted(counts)]
        scores = [emp["score"] for emp in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self):
        """Return a human-readable statistics summary."""
        if not self._employees:
            return "No employee data loaded."
        stats = self.statistics()
        lines = [
            "Employee Statistics",
            "-" * 50,
            f"Total employees: {stats['total']}",
            "Department headcount ratios (first 2 digits of employee ID):",
        ]
        for dept, count, ratio in stats["departments"]:
            lines.append(f"  Dept {dept}: {count} ({ratio * 100:.1f}%)")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {stats['score_max']}")
        lines.append(f"  Minimum: {stats['score_min']}")
        lines.append(f"  Average: {stats['score_avg']:.2f}")
        return "\n".join(lines)

    def preview(self, ascending=True):
        """Return up to 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda emp: emp["tenure"], reverse=not ascending)
        return [dict(emp) for emp in ordered[:self.PREVIEW_SIZE]]

    def format_records(self, records):
        """Format employee records as a text table."""
        if not records:
            return "No records to display."
        lines = [f"{'No.':>4}  {'Name':<12} {'Employee ID':<12} {'Dept':<6} "
                 f"{'Points':>7} {'Tenure(m)':>10}"]
        for index, emp in enumerate(records, start=1):
            lines.append(
                f"{index:>4}  {emp['name']:<12} {emp['employee_id']:<12} "
                f"{get_department(emp['employee_id']):<6} {emp['score']:>7} {emp['tenure']:>10}"
            )
        return "\n".join(lines)

    def query_by_id(self, employee_id):
        """Return a copy of the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for emp in self._employees:
            if emp["employee_id"] == target:
                return dict(emp)
        return None
