"""Employee list import, summary statistics, preview and query."""
from __future__ import annotations

import os
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from modules.models import Employee
from utils.file_utils import FileUtils


class ImportFormatError(Exception):
    """Raised when an employee list cannot be imported. The message is in Chinese."""


DELIMITER_PATTERN = re.compile(r"[,\t;，；]")
HEADER_KEYWORDS = {"name", "姓名"}
DIGITS_PATTERN = re.compile(r"\d+")
TWO_PLACES = Decimal("0.01")


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10

    def __init__(self) -> None:
        self.employees: list[Employee] = []
        self.source_file_path: str | None = None
        self.imported_at: datetime | None = None
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> int:
        """Import employees from a CSV/text file. Returns the number of people imported."""
        try:
            text = self._file_utils.read_text_file(path)
        except FileNotFoundError:
            raise ImportFormatError(f"文件不存在：{path}，导入已终止。")
        except OSError as exc:
            raise ImportFormatError(f"无法读取文件（{exc}），导入已终止。")
        employees = self.parse_lines(text.splitlines())
        self.employees = employees
        self.source_file_path = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(employees)

    def parse_lines(self, lines) -> list[Employee]:
        """Parse text lines of the form: name,employee_id,points,tenure_months."""
        employees: list[Employee] = []
        seen_ids: set[str] = set()
        first_row = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.replace("\ufeff", "").strip()
            if not line:
                continue
            fields = [field.strip() for field in DELIMITER_PATTERN.split(line)]
            if first_row and fields[0].lower() in HEADER_KEYWORDS:
                first_row = False
                continue
            first_row = False
            employees.append(self._parse_record(fields, line_no, seen_ids))
        if not employees:
            raise ImportFormatError("文件中没有有效的员工记录，导入已终止。")
        return employees

    def _parse_record(self, fields: list[str], line_no: int, seen_ids: set[str]) -> Employee:
        if len(fields) < 4:
            raise ImportFormatError(
                f"第{line_no}行格式错误：字段缺失（需要包含姓名、工号、参与积分、在职月数四个字段），导入已终止。"
            )
        if len(fields) > 4:
            raise ImportFormatError(f"第{line_no}行格式错误：字段数量超过四个，导入已终止。")
        name, employee_id, points_text, tenure_text = fields
        if not name:
            raise ImportFormatError(f"第{line_no}行格式错误：姓名字段为空，导入已终止。")
        if not employee_id:
            raise ImportFormatError(f"第{line_no}行格式错误：工号字段为空，导入已终止。")
        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise ImportFormatError(
                f"第{line_no}行格式错误：工号前两位必须为数字（用于解析部门），导入已终止。"
            )
        if employee_id in seen_ids:
            raise ImportFormatError(f"第{line_no}行错误：工号 {employee_id} 重复，导入已终止。")
        if not points_text:
            raise ImportFormatError(f"第{line_no}行格式错误：参与积分字段缺失，导入已终止。")
        if not DIGITS_PATTERN.fullmatch(points_text):
            raise ImportFormatError(f"第{line_no}行格式错误：参与积分必须为非负整数，导入已终止。")
        if not tenure_text:
            raise ImportFormatError(f"第{line_no}行格式错误：在职月数字段缺失，导入已终止。")
        if not DIGITS_PATTERN.fullmatch(tenure_text):
            raise ImportFormatError(f"第{line_no}行格式错误：在职月数必须为非负整数，导入已终止。")
        seen_ids.add(employee_id)
        return Employee(
            name=name,
            employee_id=employee_id,
            participation_points=int(points_text),
            length_of_employment_months=int(tenure_text),
        )

    # ----------------------------------------------------------------- summary
    def build_summary(self) -> dict:
        """Compute total headcount, department ratios and points statistics."""
        if not self.employees:
            raise ValueError("No employee data has been imported.")
        total = len(self.employees)
        counts = Counter(employee.department for employee in self.employees)
        departments = []
        for code in sorted(counts):
            headcount = counts[code]
            ratio = (Decimal(headcount) * 100 / Decimal(total)).quantize(TWO_PLACES, ROUND_HALF_UP)
            departments.append({"code": code, "headcount": headcount, "ratio_percent": ratio})
        scores = [employee.participation_points for employee in self.employees]
        average = (Decimal(sum(scores)) / Decimal(total)).quantize(TWO_PLACES, ROUND_HALF_UP)
        return {
            "total": total,
            "departments": departments,
            "max_points": max(scores),
            "min_points": min(scores),
            "avg_points": average,
        }

    def print_summary(self) -> None:
        summary = self.build_summary()
        print("\n=== Employee List Summary ===")
        print(f"Total people: {summary['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for dept in summary["departments"]:
            print(f"  Dept {dept['code']}: {dept['headcount']} people ({dept['ratio_percent']}%)")
        print(
            "Participation points - max: {}, min: {}, average: {}".format(
                summary["max_points"], summary["min_points"], summary["avg_points"]
            )
        )

    # ----------------------------------------------------------- preview/query
    def preview(self, ascending: bool = True) -> list[Employee]:
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(
            self.employees,
            key=lambda employee: employee.length_of_employment_months,
            reverse=not ascending,
        )
        return ordered[: self.PREVIEW_SIZE]

    def find_by_id(self, employee_id: str) -> Employee | None:
        """Precise employee lookup by employee ID."""
        target = employee_id.strip()
        for employee in self.employees:
            if employee.employee_id == target:
                return employee
        return None
