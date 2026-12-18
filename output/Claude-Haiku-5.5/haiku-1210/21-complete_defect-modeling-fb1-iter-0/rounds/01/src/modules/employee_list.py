"""Employee list import, validation, statistics and query."""

import re
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class ImportFormatError(Exception):
    """Raised when an employee list file is missing or has an invalid format."""


def department_code(employee_id):
    """Return the department code, i.e. the first 2 characters of the employee ID."""
    return str(employee_id)[:2]


class EmployeeList:
    """Holds the imported employee list and provides statistics and queries.

    Each employee is a dict with keys: "name", "employee_id", "score", "tenure".
    """

    PREVIEW_SIZE = 10
    FIELD_COUNT = 4
    HEADER_KEYWORDS = ("name", "姓名")

    def __init__(self):
        self.source_file_path = ""
        self.imported_at = None
        self.employees = []
        self._file_utils = FileUtils()

    @property
    def total_count(self):
        """Total number of employees currently loaded."""
        return len(self.employees)

    def import_file(self, path):
        """Import an employee list from a CSV/TXT file.

        Returns the number of imported employees. Raises ImportFormatError on any problem,
        in which case the previously loaded list is left untouched.
        """
        if not self._file_utils.file_exists(path):
            raise ImportFormatError(f"文件不存在：{path}")
        try:
            text = self._file_utils.read_text(path)
        except (OSError, ValueError) as exc:
            raise ImportFormatError(f"无法读取文件：{exc}")

        employees = self.parse_text(text)
        self.employees = employees
        self.source_file_path = path
        self.imported_at = datetime.now()
        return self.total_count

    def parse_text(self, text):
        """Parse CSV/text content into a list of employee dicts. Raises ImportFormatError."""
        employees = []
        seen_ids = set()
        first_record_checked = False

        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            fields = [part.strip() for part in re.split(r"[,\t]", line)]

            if not first_record_checked:
                first_record_checked = True
                if self._is_header(fields):
                    continue

            if len(fields) < self.FIELD_COUNT:
                raise ImportFormatError(
                    f"第{line_no}行格式错误：缺少必要字段（应包含姓名、员工编号、参与积分、在职月数），导入已终止。"
                )
            if len(fields) > self.FIELD_COUNT:
                raise ImportFormatError(
                    f"第{line_no}行格式错误：字段数量超出要求（应为4个字段：姓名、员工编号、参与积分、在职月数），导入已终止。"
                )

            name, employee_id, points_text, tenure_text = fields

            if not name:
                raise ImportFormatError(f"第{line_no}行格式错误：姓名不能为空，导入已终止。")
            if not employee_id:
                raise ImportFormatError(f"第{line_no}行格式错误：员工编号不能为空，导入已终止。")
            if len(employee_id) < 2:
                raise ImportFormatError(
                    f"第{line_no}行格式错误：员工编号至少需要2位字符（用于解析部门），导入已终止。"
                )
            if employee_id in seen_ids:
                raise ImportFormatError(f"第{line_no}行错误：员工编号 {employee_id} 重复，导入已终止。")

            points = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "在职月数")

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise ImportFormatError("文件中没有有效的员工记录，导入已终止。")
        return employees

    def _is_header(self, fields):
        """Decide whether the first non-empty line is a header row."""
        if not fields:
            return False
        if fields[0] in self.HEADER_KEYWORDS or fields[0].lower() in self.HEADER_KEYWORDS:
            return True
        return False

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_label):
        """Parse a non-negative integer field or raise ImportFormatError."""
        if not text:
            raise ImportFormatError(f"第{line_no}行缺少字段：{field_label}，导入已终止。")
        if not re.fullmatch(r"\d+", text):
            raise ImportFormatError(
                f"第{line_no}行格式错误：{field_label} 必须为非负整数（当前值：{text}），导入已终止。"
            )
        return int(text)

    def build_summary(self):
        """Compute summary statistics: total, department ratios and points distribution."""
        total = self.total_count
        if total == 0:
            return {"total": 0, "departments": [], "max": 0, "min": 0, "average": 0.0}

        counts = Counter(department_code(emp["employee_id"]) for emp in self.employees)
        departments = [(code, counts[code], counts[code] / total) for code in sorted(counts)]
        scores = [emp["score"] for emp in self.employees]
        return {
            "total": total,
            "departments": departments,
            "max": max(scores),
            "min": min(scores),
            "average": sum(scores) / total,
        }

    def format_summary(self):
        """Return a human-readable summary of the loaded employee list."""
        if self.total_count == 0:
            return "No employee data loaded."
        summary = self.build_summary()
        lines = [
            f"Source file: {self.source_file_path}",
            f"Imported at: {self.imported_at.strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total employees: {summary['total']}",
            "Department headcount ratios:",
        ]
        for code, count, ratio in summary["departments"]:
            lines.append(f"  Dept {code}: {count} ({ratio * 100:.2f}%)")
        lines.append(
            f"Participation points - max: {summary['max']}, "
            f"min: {summary['min']}, average: {summary['average']:.2f}"
        )
        return "\n".join(lines)

    def preview(self, ascending=True):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=not ascending)
        return ordered[: self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Return the employee with the exact given ID, or None if not found."""
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None
