"""Employee list import, statistics, preview and query."""

import os
import re
import unicodedata
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee file is missing or malformed (message in Chinese)."""


SEPARATOR_PATTERN = re.compile(r"[,\t;，；]")
HEADER_FIRST_FIELDS = {"name", "姓名"}
ID_PATTERN = re.compile(r"\d{2}[0-9A-Za-z]*")
INT_PATTERN = re.compile(r"\d+")


def get_department(employee_id: str) -> str:
    """Department code is the first 2 characters of the employee ID."""
    return str(employee_id)[:2]


def display_width(text) -> int:
    """Display width of text in a terminal (East Asian wide characters count as 2)."""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in str(text))


def pad(text, width: int, align: str = "<") -> str:
    """Pad text to a display width, left- or right-aligned."""
    text = str(text)
    fill = max(0, width - display_width(text))
    return text + " " * fill if align == "<" else " " * fill + text


EMPLOYEE_COLUMNS = (
    ("No.", 6, "<"),
    ("Name", 14, "<"),
    ("Employee ID", 14, "<"),
    ("Dept", 7, "<"),
    ("Points", 9, ">"),
    ("Tenure(m)", 11, ">"),
)


def format_employee_table(records, start_index: int = 1) -> list:
    """Return table lines (header, separator, rows) for a list of employees."""
    header = "".join(pad(title, width, align) for title, width, align in EMPLOYEE_COLUMNS)
    total_width = sum(width for _, width, _ in EMPLOYEE_COLUMNS)
    lines = [header, "-" * total_width]
    for offset, emp in enumerate(records):
        values = (
            start_index + offset,
            emp["name"],
            emp["employee_id"],
            get_department(emp["employee_id"]),
            emp["score"],
            emp["tenure"],
        )
        row = "".join(
            pad(value, width, align)
            for value, (_, width, align) in zip(values, EMPLOYEE_COLUMNS)
        )
        lines.append(row)
    return lines


class EmployeeManager:
    """Manages the employee list: import, statistics, preview and query."""

    def __init__(self, file_utils: FileUtils = None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> list:
        """Import employees from a CSV/text file.

        Expected fields per record: name, employee ID, participation points (int),
        length of employment in months (int). Separators: comma, tab, semicolon.
        A header line is optional.

        Raises:
            EmployeeImportError: with a Chinese message if the import fails.
        """
        cleaned = path.strip().strip('"').strip("'")
        if not cleaned or not os.path.isfile(cleaned):
            raise EmployeeImportError(f"导入失败：文件不存在（{cleaned}）")
        try:
            content = self.file_utils.read_text(cleaned)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件（{exc}）") from exc
        employees = self.parse_content(content)
        self.employees = employees
        return employees

    def parse_content(self, content: str) -> list:
        """Parse raw text content into a list of employee dicts."""
        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw_line in enumerate(content.splitlines(), start=1):
            line = raw_line.strip().lstrip("\ufeff")
            if not line or line.startswith("#"):
                continue
            fields = [item.strip() for item in SEPARATOR_PATTERN.split(line)]
            if first_record and fields and fields[0].lower() in HEADER_FIRST_FIELDS:
                first_record = False
                continue
            first_record = False
            employee = self._parse_record(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行员工编号 {employee['employee_id']} 重复"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)
        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录")
        return employees

    def _parse_record(self, fields: list, line_no: int) -> dict:
        if len(fields) != 4:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行格式错误，应包含姓名、员工编号、参与积分、"
                f"司龄（月）共4个字段，实际为{len(fields)}个字段"
            )
        name, employee_id, score_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"导入失败：第{line_no}行缺少姓名字段")
        if not employee_id:
            raise EmployeeImportError(f"导入失败：第{line_no}行缺少员工编号字段")
        if not ID_PATTERN.fullmatch(employee_id):
            raise EmployeeImportError(
                f"导入失败：第{line_no}行员工编号格式错误（应为字母或数字组成，且前两位为数字）"
            )
        score = self._parse_non_negative_int(score_text, "参与积分", line_no)
        tenure = self._parse_non_negative_int(tenure_text, "司龄（月）", line_no)
        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_non_negative_int(text: str, field_name: str, line_no: int) -> int:
        if not text:
            raise EmployeeImportError(f"导入失败：第{line_no}行缺少{field_name}字段")
        if not INT_PATTERN.fullmatch(text):
            raise EmployeeImportError(
                f"导入失败：第{line_no}行{field_name}必须为非负整数，当前值为“{text}”"
            )
        return int(text)

    # -------------------------------------------------------------- statistics
    def _resolve(self, employees=None) -> list:
        return self.employees if employees is None else employees

    def summarize(self, employees=None) -> dict:
        """Compute headcount, department ratios and points distribution."""
        records = self._resolve(employees)
        total = len(records)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": None,
                "score_min": None,
                "score_avg": None,
            }
        dept_counts = Counter(get_department(e["employee_id"]) for e in records)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(dept_counts.items())
        }
        scores = [e["score"] for e in records]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_summary(self, employees=None) -> str:
        """Return a human-readable summary of the employee list."""
        records = self._resolve(employees)
        if not records:
            return "No employee data available."
        stats = self.summarize(records)
        lines = [
            "=== Employee List Summary ===",
            f"Total participants: {stats['total']}",
            "Department headcount ratios (dept = first 2 digits of employee ID):",
        ]
        for dept, info in stats["departments"].items():
            lines.append(f"  Dept {dept}: {info['count']} ({info['ratio']:.2%})")
        lines.append(
            f"Participation points - max: {stats['score_max']}, "
            f"min: {stats['score_min']}, average: {stats['score_avg']:.2f}"
        )
        return "\n".join(lines)

    # ---------------------------------------------------------- preview / query
    def preview_by_tenure(self, ascending: bool = True, limit: int = 10, employees=None) -> list:
        """Return up to `limit` records sorted by length of employment."""
        records = self._resolve(employees)
        ordered = sorted(records, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[:limit]

    def find_by_id(self, employee_id: str, employees=None):
        """Return the employee with the exact given ID, or None."""
        target = str(employee_id).strip()
        for emp in self._resolve(employees):
            if emp["employee_id"] == target:
                return emp
        return None
