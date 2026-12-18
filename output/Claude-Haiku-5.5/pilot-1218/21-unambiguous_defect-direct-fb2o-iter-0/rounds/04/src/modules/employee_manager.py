"""Employee list management: statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeManager:
    """Holds the imported employee list and provides views over it."""

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    def load_from_file(self, path):
        """Import the employee file. Replaces the current list only on success."""
        self.employees = self._file_utils.load_employee_file(path)
        return len(self.employees)

    @staticmethod
    def department_of(employee_id):
        """Department code = first 2 characters of the employee ID."""
        return employee_id[:2]

    def get_summary(self):
        """Return summary statistics as a dict."""
        total = len(self.employees)
        counts = Counter(self.department_of(e["employee_id"]) for e in self.employees)
        departments = {
            dept: {
                "count": count,
                "ratio": (count / total * 100.0) if total else 0.0,
            }
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / total) if total else 0.0,
        }

    def format_summary(self):
        """Human-readable summary text."""
        summary = self.get_summary()
        lines = [
            "=== Employee Statistics ===",
            f"Total employees: {summary['total']}",
            "Department headcount ratios (by first 2 digits of employee ID):",
        ]
        for dept, info in summary["departments"].items():
            lines.append(f"  Dept {dept}: {info['count']} ({info['ratio']:.2f}%)")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {summary['score_max']}")
        lines.append(f"  Minimum: {summary['score_min']}")
        lines.append(f"  Average: {summary['score_avg']:.2f}")
        return "\n".join(lines)

    def preview(self, descending=True, limit=10):
        """Top `limit` records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id):
        """Exact match on employee ID; returns the record or None."""
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
