"""Employee list import, statistics, preview and query."""

import re
from collections import Counter
from statistics import mean

from utils.file_utils import FileUtils


HEADER_NAMES = {"name", "姓名"}
PREVIEW_SIZE = 10
_INT_PATTERN = re.compile(r"\d+")


def _split_fields(line):
    line = line.replace("，", ",")
    if "," in line:
        return [f.strip() for f in line.split(",")]
    if "\t" in line:
        return [f.strip() for f in line.split("\t")]
    if ";" in line:
        return [f.strip() for f in line.split(";")]
    return line.split()


def _parse_non_negative_int(text, line_no, field_label):
    value = text.strip()
    if not _INT_PATTERN.fullmatch(value):
        raise ValueError(f"第{line_no}行格式错误：{field_label}必须为非负整数（当前值：'{text}'）")
    return int(value)


def parse_employee_lines(lines):
    """Parse raw text lines into employee dictionaries.

    Each record must contain: name, employee ID, participation points (integer),
    length of employment in months (integer).
    Raises ValueError with a Chinese message on any format error.
    """
    employees = []
    seen_ids = set()
    first_content_line = True

    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip().lstrip("\ufeff").strip()
        if not line:
            continue

        fields = _split_fields(line)
        if first_content_line:
            first_content_line = False
            if fields and fields[0].strip().lower() in HEADER_NAMES:
                continue

        if len(fields) < 4 or any(f == "" for f in fields[:4]) and len(fields) < 4:
            raise ValueError(
                f"第{line_no}行字段缺失：每行必须包含姓名、工号、参与积分、工作年限4个字段"
            )
        if len(fields) > 4:
            raise ValueError(
                f"第{line_no}行格式错误：字段数量超过4个（应为姓名、工号、参与积分、工作年限）"
            )

        name, employee_id, score_text, tenure_text = fields
        if not name:
            raise ValueError(f"第{line_no}行字段缺失：姓名不能为空")
        if not employee_id:
            raise ValueError(f"第{line_no}行字段缺失：工号不能为空")
        if len(employee_id) < 2 or not employee_id.isalnum():
            raise ValueError(
                f"第{line_no}行格式错误：工号'{employee_id}'无效（至少2位字母或数字，前两位为部门编码）"
            )
        if not score_text:
            raise ValueError(f"第{line_no}行字段缺失：参与积分不能为空")
        if not tenure_text:
            raise ValueError(f"第{line_no}行字段缺失：工作年限不能为空")
        if employee_id in seen_ids:
            raise ValueError(f"第{line_no}行错误：工号'{employee_id}'重复")

        score = _parse_non_negative_int(score_text, line_no, "参与积分")
        tenure = _parse_non_negative_int(tenure_text, line_no, "工作年限(月)")

        seen_ids.add(employee_id)
        employees.append(
            {
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            }
        )

    if not employees:
        raise ValueError("文件中没有有效的员工记录")
    return employees


def format_employee(employee):
    """Return a one-line textual description of an employee."""
    return (
        f"Name: {employee['name']} | ID: {employee['employee_id']} | "
        f"Dept: {employee['employee_id'][:2]} | Points: {employee['score']} | "
        f"Tenure: {employee['tenure']} months"
    )


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._employees = []

    @property
    def employees(self):
        return list(self._employees)

    def import_file(self, path):
        """Import employees from a CSV/text file. Returns the number of records imported."""
        lines = self._file_utils.read_lines(path)
        self._employees = parse_employee_lines(lines)
        return len(self._employees)

    def summary_lines(self):
        """Return summary statistics as a list of text lines."""
        employees = self._employees
        if not employees:
            return ["No employee data loaded."]

        total = len(employees)
        lines = [f"Total number of people: {total}", "Department headcount ratios:"]
        counts = Counter(e["employee_id"][:2] for e in employees)
        for dept in sorted(counts):
            count = counts[dept]
            lines.append(f"  Department {dept}: {count} ({count / total * 100:.2f}%)")

        scores = [e["score"] for e in employees]
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {max(scores)}")
        lines.append(f"  Minimum: {min(scores)}")
        lines.append(f"  Average: {mean(scores):.2f}")
        return lines

    def preview(self, order="desc"):
        """Return top 10 employees sorted by tenure ('asc' or 'desc')."""
        reverse = order != "asc"
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=reverse)
        return ordered[:PREVIEW_SIZE]

    def query(self, employee_id):
        """Return the employee with the given ID, or None if not found."""
        target = employee_id.strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return employee
        return None
