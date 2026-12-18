"""Employee list import, statistics, preview and query."""

import csv
from collections import Counter
from datetime import datetime

from utils.console import format_table
from utils.file_utils import FileUtils

PREVIEW_SIZE = 10
HEADER_KEYWORDS = {"name", "姓名"}
FIELD_LABELS = ["姓名", "工号", "参与积分", "在职月数"]


class ImportFormatError(Exception):
    """Raised when the employee file is missing fields or has an invalid format."""


def department_of(employee_id: str) -> str:
    """Department code is the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self, file_utils: FileUtils | None = None):
        self.file_utils = file_utils or FileUtils()
        self.source_file: str | None = None
        self.imported_at: datetime | None = None
        self.employees: list[dict] = []

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> list[dict]:
        """Import an employee CSV/TXT file. Raises ImportFormatError on bad input."""
        lines = self.file_utils.read_lines(path)
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return employees

    def parse_lines(self, lines: list[str]) -> list[dict]:
        """Parse raw lines into employee dicts with keys name, employee_id, score, tenure."""
        rows = [(no, line) for no, line in enumerate(lines, start=1) if line.strip()]
        if not rows:
            raise ImportFormatError("导入失败：文件为空。")

        start = 0
        header_fields = self._split(rows[0][1])
        if header_fields and header_fields[0].strip().lower() in HEADER_KEYWORDS:
            start = 1

        employees: list[dict] = []
        seen_ids: set[str] = set()
        for line_no, line in rows[start:]:
            fields = [field.strip() for field in self._split(line)]
            if len(fields) < 4:
                raise ImportFormatError(
                    f"导入失败：第{line_no}行字段缺失（应包含 姓名、工号、参与积分、在职月数 四个字段）。"
                )
            for label, value in zip(FIELD_LABELS, fields[:4]):
                if not value:
                    raise ImportFormatError(f"导入失败：第{line_no}行缺少“{label}”字段。")
            if any(fields[4:]):
                raise ImportFormatError(f"导入失败：第{line_no}行字段数量过多。")

            name, employee_id, points_text, tenure_text = fields[:4]
            if not employee_id.isdigit() or len(employee_id) < 2:
                raise ImportFormatError(f"导入失败：第{line_no}行工号格式错误（应为至少2位数字）。")
            if employee_id in seen_ids:
                raise ImportFormatError(f"导入失败：第{line_no}行工号“{employee_id}”重复。")
            seen_ids.add(employee_id)

            points = self._parse_non_negative_int(points_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)
            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": points,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise ImportFormatError("导入失败：没有有效的员工记录。")
        return employees

    @staticmethod
    def _split(line: str) -> list[str]:
        text = line.strip().replace("，", ",")
        if "," in text:
            return next(csv.reader([text]))
        if "\t" in text:
            return text.split("\t")
        return text.split()

    @staticmethod
    def _parse_non_negative_int(text: str, label: str, line_no: int) -> int:
        try:
            value = int(text)
        except ValueError:
            raise ImportFormatError(f"导入失败：第{line_no}行“{label}”必须为整数。")
        if value < 0:
            raise ImportFormatError(f"导入失败：第{line_no}行“{label}”必须为非负整数。")
        return value

    # -------------------------------------------------------------- statistics
    def summarize(self, employees: list[dict] | None = None) -> dict:
        """Compute total headcount, department ratios and points statistics."""
        employees = self.employees if employees is None else employees
        total = len(employees)
        counts = Counter(department_of(e["employee_id"]) for e in employees)
        departments = [
            (code, count, count / total if total else 0.0)
            for code, count in sorted(counts.items())
        ]
        scores = [e["score"] for e in employees]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(scores) if scores else 0,
            "min_points": min(scores) if scores else 0,
            "avg_points": round(sum(scores) / total, 2) if total else 0.0,
        }

    def print_summary(self, employees: list[dict] | None = None) -> None:
        summary = self.summarize(employees)
        print("\n===== 名单统计 =====")
        print(f"总人数: {summary['total']}")
        print("部门人数占比（按工号前两位划分）:")
        for code, count, ratio in summary["departments"]:
            print(f"  部门 {code}: {count} 人 ({ratio:.2%})")
        print("参与积分分布:")
        print(f"  最大值: {summary['max_points']}")
        print(f"  最小值: {summary['min_points']}")
        print(f"  平均值: {summary['avg_points']}")

    # ----------------------------------------------------------------- preview
    def preview(self, employees: list[dict] | None = None, descending: bool = True) -> list[dict]:
        """Return the top 10 records sorted by length of employment."""
        employees = self.employees if employees is None else employees
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:PREVIEW_SIZE]

    def print_preview(self, descending: bool = True, employees: list[dict] | None = None) -> None:
        records = self.preview(employees, descending)
        order_text = "降序" if descending else "升序"
        print(f"\n===== 名单预览（按在职月数{order_text}，前 {PREVIEW_SIZE} 条） =====")
        if not records:
            print("名单为空。")
            return
        rows = [
            [e["name"], e["employee_id"], department_of(e["employee_id"]), str(e["score"]), str(e["tenure"])]
            for e in records
        ]
        print(format_table(["Name", "Employee ID", "Dept", "Points", "Tenure(months)"], rows))

    # ------------------------------------------------------------------- query
    def find_by_id(self, employee_id: str, employees: list[dict] | None = None) -> dict | None:
        """Return the employee with the exact employee ID, or None."""
        employees = self.employees if employees is None else employees
        target = employee_id.strip()
        for employee in employees:
            if employee["employee_id"] == target:
                return employee
        return None
