"""Employee list import, statistics, preview and query."""

import os
from collections import Counter

from utils.file_utils import FileUtils


class ImportValidationError(Exception):
    """Raised when an employee list cannot be imported (message in Chinese)."""


HEADER_KEYWORDS = {
    "name", "employee_id", "score", "tenure", "points", "months",
    "姓名", "工号", "参与积分", "积分", "工龄",
}


class EmployeeManager:
    """Manages the employee list used by the lottery."""

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import an employee list from a CSV/text file.

        Returns the imported list. Raises ImportValidationError on failure.
        """
        if not os.path.isfile(path):
            raise ImportValidationError(f"文件不存在：{path}")
        try:
            lines = self.file_utils.read_lines(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise ImportValidationError(f"无法读取文件：{exc}") from exc
        employees = self.parse_lines(lines)
        self.employees = employees
        return list(employees)

    def parse_lines(self, lines):
        """Parse text lines into employee dictionaries with validation."""
        employees = []
        seen_ids = set()
        first_content_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff")
            if not line:
                continue
            fields = self._split_fields(line)

            if first_content_line:
                first_content_line = False
                if any(f.lower() in HEADER_KEYWORDS for f in fields):
                    continue  # optional header row

            if len(fields) < 4:
                raise ImportValidationError(
                    f"第{line_no}行字段缺失：需要包含姓名、工号、参与积分、工龄四个字段，"
                    f"实际只有{len(fields)}个字段。"
                )
            if len(fields) > 4:
                raise ImportValidationError(
                    f"第{line_no}行格式错误：应只包含四个字段（姓名、工号、参与积分、工龄），"
                    f"实际有{len(fields)}个字段。"
                )

            name, emp_id, score_text, tenure_text = fields
            if not name:
                raise ImportValidationError(f"第{line_no}行姓名字段缺失。")
            if not emp_id:
                raise ImportValidationError(f"第{line_no}行工号字段缺失。")
            if not emp_id.isdigit() or len(emp_id) < 2:
                raise ImportValidationError(
                    f"第{line_no}行工号格式错误：工号必须为纯数字且不少于2位。"
                )
            if emp_id in seen_ids:
                raise ImportValidationError(f"第{line_no}行工号重复：{emp_id}。")
            if not score_text:
                raise ImportValidationError(f"第{line_no}行参与积分字段缺失。")
            if not tenure_text:
                raise ImportValidationError(f"第{line_no}行工龄字段缺失。")

            score = self._parse_non_negative_int(score_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄")

            seen_ids.add(emp_id)
            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise ImportValidationError("名单为空，没有可导入的有效记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        normalized = line.replace("，", ",")
        if "," in normalized:
            parts = normalized.split(",")
        elif "\t" in normalized:
            parts = normalized.split("\t")
        else:
            parts = normalized.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_name):
        try:
            value = int(text)
        except ValueError as exc:
            raise ImportValidationError(
                f"第{line_no}行{field_name}格式错误：必须为整数，实际为“{text}”。"
            ) from exc
        if value < 0:
            raise ImportValidationError(f"第{line_no}行{field_name}不能为负数。")
        return value

    # -------------------------------------------------------------- statistics
    def compute_statistics(self, employees=None):
        """Compute headcount, department ratios and points distribution."""
        records = self.employees if employees is None else employees
        total = len(records)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": None,
                "score_min": None,
                "score_avg": None,
            }
        counts = Counter(e["employee_id"][:2] for e in records)
        departments = {
            dept: (count, count / total)
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in records]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self, stats):
        """Return statistics as a list of printable lines."""
        lines = [f"Total employees: {stats['total']}"]
        if stats["total"] == 0:
            lines.append("No employee records loaded.")
            return lines
        lines.append("Department headcount ratios (first 2 digits of employee ID):")
        for dept, (count, ratio) in stats["departments"].items():
            lines.append(f"  Department {dept}: {count} people ({ratio * 100:.2f}%)")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {stats['score_max']}")
        lines.append(f"  Minimum: {stats['score_min']}")
        lines.append(f"  Average: {stats['score_avg']:.2f}")
        return lines

    # ----------------------------------------------------------------- preview
    def preview(self, ascending=True, employees=None):
        """Return the top 10 records sorted by length of employment."""
        records = self.employees if employees is None else employees
        ordered = sorted(records, key=lambda e: e["tenure"], reverse=not ascending)
        return [dict(e) for e in ordered[:self.PREVIEW_SIZE]]

    # ------------------------------------------------------------------- query
    def query_by_id(self, employee_id, employees=None):
        """Return the employee with the exact ID, or None if not found."""
        records = self.employees if employees is None else employees
        for employee in records:
            if employee["employee_id"] == str(employee_id).strip():
                return dict(employee)
        return None
