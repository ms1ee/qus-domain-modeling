"""Employee list management: statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeManager:
    """Holds the imported employee list and provides statistics and queries."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self.source_path = None

    def import_file(self, path):
        """Import an employee file. Returns the number of records imported.

        Raises EmployeeImportError (a ValueError) if the import fails.
        """
        employees = FileUtils().read_employees(path)
        self.employees = employees
        self.source_path = path
        return len(employees)

    def is_loaded(self):
        return bool(self.employees)

    @staticmethod
    def department_of(employee_id):
        """Department is parsed from the first 2 digits of the employee ID."""
        return employee_id[:2]

    def get_summary(self):
        total = len(self.employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": None,
                "score_min": None,
                "score_avg": None,
            }
        counts = Counter(self.department_of(e["employee_id"]) for e in self.employees)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_summary(self):
        summary = self.get_summary()
        if summary["total"] == 0:
            return "No employee list loaded."
        lines = [
            "=== Employee List Summary ===",
            f"Total employees: {summary['total']}",
            "Department headcount ratios (by first 2 digits of employee ID):",
        ]
        for dept, info in summary["departments"].items():
            lines.append(f"  Department {dept}: {info['count']} ({info['ratio']:.2%})")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {summary['score_max']}")
        lines.append(f"  Minimum: {summary['score_min']}")
        lines.append(f"  Average: {summary['score_avg']:.2f}")
        return "\n".join(lines)

    def preview(self, descending=True):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None


def format_table(records):
    """Format employee records as a text table."""
    if not records:
        return "(no records)"
    header = (f"{'No.':<5}{'Name':<16}{'Employee ID':<14}"
              f"{'Dept':<8}{'Points':<9}{'Tenure(m)':<10}")
    lines = [header, "-" * len(header)]
    for index, record in enumerate(records, start=1):
        lines.append(
            f"{index:<5}{record['name']:<16}{record['employee_id']:<14}"
            f"{EmployeeManager.department_of(record['employee_id']):<8}"
            f"{record['score']:<9}{record['tenure']:<10}"
        )
    return "\n".join(lines)
