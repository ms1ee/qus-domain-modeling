"""Employee list import, statistics, preview and query."""
import datetime
import os
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


class EmployeeList:
    """Holds the imported employee list.

    Each employee is a dict with keys:
        "name", "employee_id", "score" (participation points), "tenure" (months).

    File format: one employee per line, fields separated by comma or tab
    (or whitespace when neither is present):
        name, employee_id, participation_points, length_of_employment_months
    A header line without digits is skipped if it is the first content line.
    Lines starting with '#' and blank lines are ignored.
    """

    PREVIEW_SIZE = 10

    def __init__(self):
        self.source_file_path = None
        self.imported_at = None
        self._employees = []
        self._file_utils = FileUtils()

    @property
    def total_count(self):
        return len(self._employees)

    @property
    def employees(self):
        return [dict(employee) for employee in self._employees]

    def import_from_file(self, file_path):
        """Import the employee list from a CSV/text file.

        Returns the number of imported employees. Raises EmployeeImportError
        with a Chinese message if the file is missing or malformed.
        """
        if not file_path:
            raise EmployeeImportError("导入失败：未提供文件路径，导入已终止。")
        if not os.path.isfile(file_path):
            raise EmployeeImportError(f"导入失败：文件不存在（{file_path}），导入已终止。")
        try:
            text = self._file_utils.read_text_file(file_path)
        except (OSError, ValueError):
            raise EmployeeImportError("导入失败：无法读取文件（编码或权限问题），导入已终止。")

        employees = self.parse_text(text)
        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录，导入已终止。")

        self._employees = employees
        self.source_file_path = os.path.abspath(file_path)
        self.imported_at = datetime.datetime.now()
        return len(employees)

    def parse_text(self, text):
        """Parse raw text content into a list of employee dicts."""
        employees = []
        first_content_line = True
        for line_no, raw_line in enumerate(text.splitlines(), 1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            is_first = first_content_line
            first_content_line = False

            # A header line (no digits at all) is allowed only at the top.
            if is_first and not any(ch.isdigit() for ch in line):
                continue

            fields = self._split_fields(line)
            if len(fields) < 4 or any(not field for field in fields[:4]):
                raise EmployeeImportError(
                    f"导入失败：第 {line_no} 行字段缺失或格式不正确"
                    "（需要：姓名、工号、参与积分、工龄月数），导入已终止。"
                )

            name, employee_id = fields[0], fields[1]
            score = self._parse_non_negative_int(fields[2])
            tenure = self._parse_non_negative_int(fields[3])
            if score is None or tenure is None:
                raise EmployeeImportError(
                    f"导入失败：第 {line_no} 行的参与积分和工龄月数必须为非负整数，导入已终止。"
                )
            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"导入失败：第 {line_no} 行的工号格式不正确（至少包含2位），导入已终止。"
                )

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _parse_non_negative_int(value):
        try:
            number = int(value)
        except (TypeError, ValueError):
            return None
        return number if number >= 0 else None

    @staticmethod
    def department_code(employee_id):
        """Department code is the first 2 digits/characters of the employee ID."""
        return employee_id[:2]

    def get_statistics(self):
        """Return summary statistics of the imported list."""
        total = len(self._employees)
        counts = Counter(self.department_code(e["employee_id"]) for e in self._employees)
        departments = [
            {"code": code, "headcount": count, "proportion": count / total}
            for code, count in sorted(counts.items())
        ]
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "points_max": max(scores) if scores else None,
            "points_min": min(scores) if scores else None,
            "points_avg": (sum(scores) / total) if total else None,
        }

    def preview(self, descending=True):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[:self.PREVIEW_SIZE]]

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = (employee_id or "").strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
