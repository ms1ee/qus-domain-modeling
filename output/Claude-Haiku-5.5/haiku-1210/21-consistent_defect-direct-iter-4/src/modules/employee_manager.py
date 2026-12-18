"""Employee list import, statistics, preview and query."""

import re
from collections import Counter
from statistics import mean
from typing import Optional

from utils.file_utils import FileUtils


class EmployeeImportError(ValueError):
    """Raised when the employee file contains missing or malformed data."""


class EmployeeManager:
    """Manages the employee list imported from CSV/text files."""

    HEADER_NAMES = {"name", "姓名"}
    FIELD_LABELS = ("姓名", "工号", "参与积分", "司龄(月)")
    ID_PATTERN = re.compile(r"\d{2,}")
    INT_PATTERN = re.compile(r"\d+")
    PREVIEW_LIMIT = 10

    def __init__(self):
        self._employees: list[dict] = []
        self._file_utils = FileUtils()

    @property
    def employees(self) -> list[dict]:
        """Return a shallow copy of the loaded employee list."""
        return [dict(emp) for emp in self._employees]

    def has_employees(self) -> bool:
        return bool(self._employees)

    def load_from_file(self, path: str) -> int:
        """Import employees from a CSV/text file. Returns the number of records imported.

        Each line must contain: name, employee ID, participation points (integer),
        length of employment in months (integer), separated by comma, tab or whitespace.
        A header line (name/姓名) is skipped if present on the first data line.
        """
        lines = self._file_utils.read_lines(path)
        employees: list[dict] = []
        seen_ids: set[str] = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_fields(line)

            if first_data_line:
                first_data_line = False
                if fields and fields[0].strip().lower() in self.HEADER_NAMES:
                    continue

            employee = self._parse_record(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行工号重复：{employee['employee_id']}"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录")

        self._employees = employees
        return len(employees)

    def _split_fields(self, line: str) -> list[str]:
        normalized = line.replace("，", ",")
        if "," in normalized:
            return [field.strip() for field in normalized.split(",")]
        if "\t" in line:
            return [field.strip() for field in line.split("\t")]
        return line.split()

    def _parse_record(self, fields: list[str], line_no: int) -> dict:
        if len(fields) > len(self.FIELD_LABELS):
            raise EmployeeImportError(
                f"第{line_no}行字段数量过多，应仅包含姓名、工号、参与积分、司龄(月)四个字段"
            )
        if len(fields) < len(self.FIELD_LABELS):
            missing = self.FIELD_LABELS[len(fields):]
            raise EmployeeImportError(
                f"第{line_no}行缺少字段：{'、'.join(missing)}"
            )
        for label, value in zip(self.FIELD_LABELS, fields):
            if not value:
                raise EmployeeImportError(f"第{line_no}行缺少字段：{label}")

        name, employee_id, points_text, tenure_text = fields

        if not self.ID_PATTERN.fullmatch(employee_id):
            raise EmployeeImportError(
                f"第{line_no}行工号格式不正确（应为至少两位数字）：{employee_id}"
            )
        if not self.INT_PATTERN.fullmatch(points_text):
            raise EmployeeImportError(
                f"第{line_no}行参与积分格式不正确（应为非负整数）：{points_text}"
            )
        if not self.INT_PATTERN.fullmatch(tenure_text):
            raise EmployeeImportError(
                f"第{line_no}行司龄格式不正确（应为非负整数月数）：{tenure_text}"
            )

        return {
            "name": name,
            "employee_id": employee_id,
            "score": int(points_text),
            "tenure": int(tenure_text),
            "department": self.department_of(employee_id),
        }

    @staticmethod
    def department_of(employee_id: str) -> str:
        """Department is parsed from the first 2 digits of the employee ID."""
        return str(employee_id)[:2]

    def statistics(self) -> dict:
        """Return summary statistics of the loaded employees."""
        employees = self._employees
        total = len(employees)
        counts = Counter(emp["department"] for emp in employees)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        scores = [emp["score"] for emp in employees]
        return {
            "total": total,
            "departments": departments,
            "score": {
                "max": max(scores),
                "min": min(scores),
                "avg": mean(scores),
            },
        }

    def preview(self, ascending: bool = True) -> list[dict]:
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(
            self._employees, key=lambda emp: emp["tenure"], reverse=not ascending
        )
        return [dict(emp) for emp in ordered[: self.PREVIEW_LIMIT]]

    def find_by_id(self, employee_id: str) -> Optional[dict]:
        """Return the employee with the exact given ID, or None."""
        for emp in self._employees:
            if emp["employee_id"] == str(employee_id).strip():
                return dict(emp)
        return None
