"""Employee list import, statistics, preview and query."""

import re
import statistics
from collections import Counter

from utils.file_utils import FileUtils


class ImportFormatError(Exception):
    """Raised when the employee list file is missing fields or malformed."""


class EmployeeManager:
    """Manages the employee list imported from CSV/text files."""

    FIELD_LABELS = ("姓名", "工号", "参与积分", "工龄")
    HEADER_KEYWORDS = {
        "name", "姓名", "employee_id", "employee id", "id", "工号", "员工编号",
        "points", "score", "积分", "参与积分", "tenure", "工龄", "司龄",
        "入职月数", "length of employment",
    }
    PREVIEW_SIZE = 10

    def __init__(self):
        self._employees: list[dict] = []
        self._file_utils = FileUtils()

    @property
    def employees(self) -> list[dict]:
        """Return a copy of the employee list."""
        return [dict(e) for e in self._employees]

    def has_employees(self) -> bool:
        return bool(self._employees)

    def load_from_file(self, path: str) -> int:
        """Import employees from a CSV/text file.

        Each record must contain: name, employee ID, participation points
        (integer) and length of employment in months (integer).
        Returns the number of imported employees.
        """
        lines = self._file_utils.read_text_file(path)
        self._employees = self.parse_lines(lines)
        return len(self._employees)

    def parse_lines(self, lines: list[str]) -> list[dict]:
        """Parse raw text lines into employee dictionaries."""
        employees: list[dict] = []
        seen_ids: set[str] = set()
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)
            if first_record:
                first_record = False
                if self._is_header(fields):
                    continue
            employee = self._parse_record(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise ImportFormatError(
                    f"第{line_no}行：工号 {employee['employee_id']} 重复"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)
        if not employees:
            raise ImportFormatError("名单为空，未导入任何有效记录")
        return employees

    @staticmethod
    def _split_fields(line: str) -> list[str]:
        normalized = line.replace("\uff0c", ",")
        if "," in normalized:
            parts = normalized.split(",")
        elif "\t" in normalized:
            parts = normalized.split("\t")
        else:
            parts = normalized.split()
        fields = [part.strip() for part in parts]
        while fields and fields[-1] == "":
            fields.pop()
        return fields

    def _is_header(self, fields: list[str]) -> bool:
        return any(field.lower() in self.HEADER_KEYWORDS for field in fields)

    def _parse_record(self, fields: list[str], line_no: int) -> dict:
        if len(fields) < 4:
            raise ImportFormatError(
                f"第{line_no}行：字段缺失，需要 4 个字段（姓名、工号、参与积分、工龄），"
                f"实际为 {len(fields)} 个"
            )
        if len(fields) > 4:
            raise ImportFormatError(
                f"第{line_no}行：字段数量过多，需要 4 个字段（姓名、工号、参与积分、工龄），"
                f"实际为 {len(fields)} 个"
            )
        for label, value in zip(self.FIELD_LABELS, fields):
            if value == "":
                raise ImportFormatError(f"第{line_no}行：缺少“{label}”字段")

        name, employee_id, score_text, tenure_text = fields

        if len(employee_id) < 2 or not employee_id.isalnum():
            raise ImportFormatError(f"第{line_no}行：工号格式不正确（{employee_id}）")
        if not re.fullmatch(r"[+-]?\d+", score_text):
            raise ImportFormatError(f"第{line_no}行：参与积分必须为整数（{score_text}）")
        if not re.fullmatch(r"\d+", tenure_text):
            raise ImportFormatError(f"第{line_no}行：工龄必须为非负整数（{tenure_text}）")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": int(score_text),
            "tenure": int(tenure_text),
        }

    @staticmethod
    def department_of(employee: dict) -> str:
        """Department is the first 2 characters of the employee ID."""
        return str(employee["employee_id"])[:2]

    def get_statistics(self) -> dict:
        """Return summary statistics of the current employee list."""
        total = len(self._employees)
        if total == 0:
            return {"total": 0, "departments": {}, "score": None}
        counts = Counter(self.department_of(e) for e in self._employees)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score": {
                "max": max(scores),
                "min": min(scores),
                "mean": statistics.mean(scores),
            },
        }

    def preview(self, descending: bool = False) -> list[dict]:
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[:self.PREVIEW_SIZE]]

    def query_by_id(self, employee_id: str) -> dict | None:
        """Return the employee with the exact employee ID, or None."""
        target = employee_id.strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
