"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils

FIELD_COUNT = 4
DELIMITER_PATTERN = re.compile(r"[,\uff0c\t]")
HEADER_KEYWORDS = {
    "name", "employee_id", "employeeid", "id", "points", "score", "tenure",
    "\u59d3\u540d", "\u5de5\u53f7", "\u79ef\u5206", "\u5de5\u9f84",
}
EMPLOYEE_ID_PATTERN = re.compile(r"\d{2}\w*")


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported. The message is in Chinese."""


def get_department(employee_id):
    """Return the department code, i.e. the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Manages the employee list loaded from a CSV/text file."""

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    def import_from_file(self, path):
        """Import the employee list from a file and return the number of records.

        Format per line: name,employee_id,participation_points,length_of_employment_months
        """
        lines = self._file_utils.read_text_lines(path)
        employees = self.parse_lines(lines)
        self.employees = employees
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw text lines into employee dictionaries.

        Raises EmployeeImportError (Chinese message) when the format is wrong.
        """
        employees = []
        seen_ids = set()
        first_content_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue

            fields = [field.strip() for field in DELIMITER_PATTERN.split(line)]

            if first_content_line:
                first_content_line = False
                if self._is_header(fields):
                    continue

            if len(fields) < FIELD_COUNT or any(f == "" for f in fields[:FIELD_COUNT]):
                raise EmployeeImportError(
                    f"\u7b2c{line_no}\u884c\u683c\u5f0f\u9519\u8bef\uff1a"
                    "\u5b57\u6bb5\u4e0d\u5b8c\u6574\uff08\u9700\u8981\u59d3\u540d\u3001\u5de5\u53f7\u3001"
                    "\u79ef\u5206\u3001\u5de5\u9f84\u56db\u9879\uff09\uff0c\u5bfc\u5165\u5df2\u7ec8\u6b62\u3002"
                )
            if len(fields) > FIELD_COUNT:
                raise EmployeeImportError(
                    f"\u7b2c{line_no}\u884c\u683c\u5f0f\u9519\u8bef\uff1a"
                    "\u5b57\u6bb5\u6570\u91cf\u8fc7\u591a\uff08\u5e94\u4e3a\u59d3\u540d\u3001\u5de5\u53f7\u3001"
                    "\u79ef\u5206\u3001\u5de5\u9f84\u56db\u9879\uff09\uff0c\u5bfc\u5165\u5df2\u7ec8\u6b62\u3002"
                )

            name, employee_id, points_text, tenure_text = fields

            if not EMPLOYEE_ID_PATTERN.fullmatch(employee_id):
                raise EmployeeImportError(
                    f"\u7b2c{line_no}\u884c\u9519\u8bef\uff1a\u5de5\u53f7\u683c\u5f0f\u4e0d\u6b63\u786e"
                    "\uff08\u524d\u4e24\u4f4d\u5fc5\u987b\u4e3a\u6570\u5b57\uff09\uff0c\u5bfc\u5165\u5df2\u7ec8\u6b62\u3002"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(
                    f"\u7b2c{line_no}\u884c\u9519\u8bef\uff1a\u5de5\u53f7 {employee_id} \u91cd\u590d\uff0c"
                    "\u5bfc\u5165\u5df2\u7ec8\u6b62\u3002"
                )

            try:
                points = int(points_text)
            except ValueError:
                points = None
            if points is None or points < 0:
                raise EmployeeImportError(
                    f"\u7b2c{line_no}\u884c\u9519\u8bef\uff1a\u79ef\u5206\u5fc5\u987b\u4e3a\u975e\u8d1f\u6574\u6570"
                    "\uff0c\u5bfc\u5165\u5df2\u7ec8\u6b62\u3002"
                )

            try:
                tenure = int(tenure_text)
            except ValueError:
                tenure = None
            if tenure is None or tenure < 0:
                raise EmployeeImportError(
                    f"\u7b2c{line_no}\u884c\u9519\u8bef\uff1a\u5de5\u9f84\uff08\u6708\uff09\u5fc5\u987b\u4e3a"
                    "\u975e\u8d1f\u6574\u6570\uff0c\u5bfc\u5165\u5df2\u7ec8\u6b62\u3002"
                )

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
                "department": get_department(employee_id),
            })

        if not employees:
            raise EmployeeImportError(
                "\u540d\u5355\u4e2d\u6ca1\u6709\u6709\u6548\u8bb0\u5f55\uff0c\u5bfc\u5165\u5df2\u7ec8\u6b62\u3002"
            )
        return employees

    @staticmethod
    def _is_header(fields):
        matches = sum(1 for field in fields if field.lower() in HEADER_KEYWORDS)
        return matches >= 2

    def get_statistics(self):
        """Return summary statistics for the loaded employee list."""
        total = len(self.employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": 0,
                "score_min": 0,
                "score_avg": 0.0,
            }
        counts = Counter(get_department(e["employee_id"]) for e in self.employees)
        departments = {
            dept: (count, count / total) for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def display_statistics(self):
        """Print summary statistics to the terminal."""
        stats = self.get_statistics()
        print("\n=== Employee List Statistics ===")
        print(f"Total number of people: {stats['total']}")
        if stats["total"] == 0:
            print("No employee data loaded.")
            return
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept, (count, ratio) in stats["departments"].items():
            print(f"  Department {dept}: {count} people ({ratio * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    def get_preview(self, order="desc", limit=10):
        """Return up to `limit` records sorted by length of employment."""
        reverse = order == "desc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)
        return ordered[:limit]

    def query_by_id(self, employee_id):
        """Return the employee with the exact ID, or None if not found."""
        key = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == key:
                return employee
        return None
