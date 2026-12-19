"""Employee list management: import summary, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


def get_department(employee_id):
    """Department code = first 2 digits of the employee ID."""
    return str(employee_id)[:2]


def format_employee_table(records):
    """Return table lines (header + rows) for a list of employee dicts."""
    header = (
        f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Department':<12}"
        f"{'Points':>8}{'Tenure(mo)':>12}"
    )
    lines = [header, "-" * len(header)]
    for index, emp in enumerate(records, start=1):
        lines.append(
            f"{index:<5}{emp['name']:<16}{emp['employee_id']:<14}"
            f"{get_department(emp['employee_id']):<12}"
            f"{emp['score']:>8}{emp['tenure']:>12}"
        )
    return lines


class EmployeeManager:
    """Holds the imported employee list and provides statistics and queries."""

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self.employees = []
        self._file_utils = file_utils or FileUtils()

    def load(self, path):
        """Import employees. On failure the previous data is kept and ValueError is raised."""
        self.employees = self._file_utils.read_employee_file(path)
        return list(self.employees)

    def has_data(self):
        return bool(self.employees)

    def department_stats(self):
        """Return {department: (headcount, ratio)}."""
        total = len(self.employees)
        counts = Counter(get_department(e["employee_id"]) for e in self.employees)
        return {
            dept: (count, count / total if total else 0.0)
            for dept, count in sorted(counts.items())
        }

    def score_stats(self):
        """Return (max, min, average) of participation points."""
        scores = [e["score"] for e in self.employees]
        if not scores:
            return 0, 0, 0.0
        return max(scores), min(scores), sum(scores) / len(scores)

    def summary_lines(self):
        total = len(self.employees)
        lines = [
            "=== Employee List Summary ===",
            f"Total employees: {total}",
            "",
            "Department headcount ratios:",
        ]
        for dept, (count, ratio) in self.department_stats().items():
            lines.append(f"  Dept {dept}: {count} ({ratio * 100:.2f}%)")
        max_s, min_s, avg_s = self.score_stats()
        lines += [
            "",
            "Participation points distribution:",
            f"  Maximum: {max_s}",
            f"  Minimum: {min_s}",
            f"  Average: {avg_s:.2f}",
        ]
        return lines

    def print_summary(self):
        print("\n".join(self.summary_lines()))

    def preview(self, ascending=True):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[: self.PREVIEW_SIZE]

    def query(self, employee_id):
        """Find an employee by exact employee ID; returns None if not found."""
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None
