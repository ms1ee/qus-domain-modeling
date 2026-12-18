"""Employee list import, statistics, preview and query."""
import re

from utils.file_utils import FileUtils
from utils.formatting import format_table


class EmployeeListError(Exception):
    """Raised when the employee list is missing fields or is malformed."""


PREVIEW_SIZE = 10
_HEADER_NAMES = {"name", "姓名"}
_SPLIT_PATTERN = re.compile(r"[,\t;，；]")


def get_department(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return employee_id[:2]


def _parse_int(text):
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


class EmployeeManager:
    """Imports and manages the employee list."""

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    def import_file(self, path):
        """Import a CSV/text employee list. Raises EmployeeListError on failure.

        On failure the previously loaded list is left unchanged.
        """
        try:
            lines = self._file_utils.read_lines(path)
        except OSError as exc:
            raise EmployeeListError(f"无法读取文件：{exc}") from exc
        employees = self.parse_lines(lines)
        self.employees = employees
        return employees

    @staticmethod
    def parse_lines(lines):
        """Parse text lines of 'name, employee ID, points, tenure months' records."""
        employees = []
        seen_ids = set()
        first_content_line = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.replace("\ufeff", "").strip()
            if not line:
                continue
            parts = [p.strip() for p in _SPLIT_PATTERN.split(line)]
            if first_content_line:
                first_content_line = False
                if (len(parts) >= 3 and parts[0].lower() in _HEADER_NAMES
                        and _parse_int(parts[2]) is None):
                    continue
            if len(parts) < 4 or any(p == "" for p in parts[:4]):
                raise EmployeeListError(
                    f"第{line_no}行格式错误：字段缺失（需要包含：姓名、工号、参与积分、工龄月数）。"
                )
            name, emp_id, score_text, tenure_text = parts[:4]
            if len(emp_id) < 2 or not emp_id[:2].isdigit():
                raise EmployeeListError(
                    f"第{line_no}行格式错误：工号 '{emp_id}' 无效（工号前两位必须为数字部门码）。"
                )
            score = _parse_int(score_text)
            if score is None:
                raise EmployeeListError(f"第{line_no}行格式错误：参与积分必须为整数。")
            tenure = _parse_int(tenure_text)
            if tenure is None or tenure < 0:
                raise EmployeeListError(f"第{line_no}行格式错误：工龄（月）必须为非负整数。")
            if emp_id in seen_ids:
                raise EmployeeListError(f"第{line_no}行错误：工号 '{emp_id}' 重复。")
            seen_ids.add(emp_id)
            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })
        if not employees:
            raise EmployeeListError("名单为空，未导入任何员工记录。")
        return employees

    @staticmethod
    def summary(employees):
        """Return summary statistics of the employee list."""
        total = len(employees)
        dept_counts = {}
        for emp in employees:
            dept = get_department(emp["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(dept_counts.items())
        }
        scores = [e["score"] for e in employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / total) if total else 0.0,
        }

    def print_summary(self, employees):
        """Print the import summary."""
        stats = self.summary(employees)
        print("\n----- Employee List Summary -----")
        print(f"Total number of people: {stats['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        rows = [[dept, info["count"], f"{info['ratio'] * 100:.2f}%"]
                for dept, info in stats["departments"].items()]
        print(format_table(["Department", "Headcount", "Ratio"], rows))
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")
        print("---------------------------------")

    @staticmethod
    def preview(employees, descending=True):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:PREVIEW_SIZE]

    @staticmethod
    def find_by_id(employees, employee_id):
        """Return the employee with the given ID, or None."""
        for emp in employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None
