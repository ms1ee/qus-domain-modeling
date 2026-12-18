"""Employee list import, statistics, preview and query."""

import re

from utils.file_utils import FileUtils

_FIELD_SPLIT_PATTERN = re.compile(r"[,\uff0c;\uff1b\t]")
_HEADER_NAMES = {"name", "\u59d3\u540d"}  # "name", "姓名"
_INTEGER_PATTERN = re.compile(r"\d+")


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported. The message is in Chinese."""


def department_of(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeManager:
    """Imports and manages the employee list."""

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []

    def import_file(self, path):
        """Import employees from a CSV/text file.

        Each record must contain: name, employee ID, participation points
        (non-negative integer) and length of employment in months (non-negative integer).
        Raises EmployeeImportError (Chinese message) on any failure.
        """
        try:
            lines = self.file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"导入失败：文件不存在（{path}）。")
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件（{exc}）。")
        self.employees = self.parse_lines(lines)
        return self.employees

    @staticmethod
    def parse_lines(lines):
        """Parse raw text lines into employee dictionaries."""
        records = []
        seen_ids = set()
        first_content_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff")
            if not line:
                continue

            fields = [field.strip() for field in _FIELD_SPLIT_PATTERN.split(line)]

            if first_content_line:
                first_content_line = False
                if fields and fields[0].lower() in _HEADER_NAMES:
                    continue  # optional header row

            if len(fields) != 4 or any(field == "" for field in fields):
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行格式错误，必须包含姓名、工号、参与积分、"
                    "工作年限四个字段，且字段不能为空。"
                )

            name, employee_id, score_text, tenure_text = fields

            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行工号格式错误，工号前两位必须为数字。"
                )
            if not _INTEGER_PATTERN.fullmatch(score_text):
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行参与积分必须为非负整数。"
                )
            if not _INTEGER_PATTERN.fullmatch(tenure_text):
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行工作年限必须为非负整数（月）。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行工号 {employee_id} 重复。"
                )

            seen_ids.add(employee_id)
            records.append({
                "name": name,
                "employee_id": employee_id,
                "score": int(score_text),
                "tenure": int(tenure_text),
            })

        if not records:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。")
        return records

    def get_statistics(self):
        """Return summary statistics, or None if no employees are loaded."""
        employees = self.employees
        total = len(employees)
        if total == 0:
            return None

        counts = {}
        for emp in employees:
            dept = department_of(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1

        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        scores = [emp["score"] for emp in employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def show_statistics(self):
        stats = self.get_statistics()
        if stats is None:
            print("No employee data loaded.")
            return
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratio:")
        for dept, info in stats["departments"].items():
            print(f"  Dept {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Max: {stats['score_max']}")
        print(f"  Min: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    def preview(self, descending=True):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Return the employee with the given ID, or None."""
        target = employee_id.strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None
