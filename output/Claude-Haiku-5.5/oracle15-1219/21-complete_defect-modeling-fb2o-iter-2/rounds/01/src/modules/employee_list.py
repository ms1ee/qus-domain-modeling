"""Employee list import, statistics, preview and query."""

import csv
import os
import statistics
from datetime import datetime

from utils.file_utils import FileUtils


class LotteryDataError(ValueError):
    """Raised when an employee list file is missing fields or malformed."""


class EmployeeList:
    """Holds the imported employee list and provides statistics and queries.

    Each employee is a dict with keys: name, employee_id, score, tenure.
    """

    HEADER_NAMES = {"name", "姓名"}
    FIELD_COUNT = 4
    PREVIEW_LIMIT = 10

    def __init__(self):
        self.source_file_path = ""
        self.employees = []
        self.imported_at = None
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path: str) -> int:
        """Import employees from a CSV/text file. Returns the total count.

        On failure a LotteryDataError (Chinese message) is raised and the
        previously loaded list is left untouched.
        """
        path = path.strip().strip('"')
        if not self._file_utils.file_exists(path):
            raise LotteryDataError(f"文件不存在: {path}")
        lines = self._file_utils.read_lines(path)
        employees = self.parse_lines(lines)
        if not employees:
            raise LotteryDataError("文件中没有有效的员工记录")
        self.employees = employees
        self.source_file_path = os.path.abspath(path)
        self.imported_at = datetime.now()
        return self.total_count

    def parse_lines(self, lines: list) -> list:
        """Parse raw text lines into employee dicts."""
        employees = []
        seen_ids = set()
        is_first_record = True
        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if is_first_record:
                is_first_record = False
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue  # optional header row

            if len(fields) < self.FIELD_COUNT or any(
                not field for field in fields[: self.FIELD_COUNT]
            ):
                raise LotteryDataError(
                    f"第{line_no}行字段缺失或格式错误：每行必须包含 姓名、工号、参与积分、在职月数 四个字段"
                )
            if len(fields) > self.FIELD_COUNT:
                raise LotteryDataError(f"第{line_no}行字段过多，格式错误")

            name, employee_id, points_text, tenure_text = fields
            if employee_id in seen_ids:
                raise LotteryDataError(f"第{line_no}行工号 {employee_id} 重复")
            points = self._parse_non_negative_int(points_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)

            seen_ids.add(employee_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": points,
                    "tenure": tenure,
                }
            )
        return employees

    @staticmethod
    def _split_fields(line: str) -> list:
        if "," in line:
            row = next(csv.reader([line]))
        elif "\t" in line:
            row = line.split("\t")
        else:
            row = line.split()
        return [field.strip() for field in row]

    @staticmethod
    def _parse_non_negative_int(text: str, label: str, line_no: int) -> int:
        try:
            value = int(text)
        except ValueError:
            raise LotteryDataError(f"第{line_no}行{label}必须为整数")
        if value < 0:
            raise LotteryDataError(f"第{line_no}行{label}必须为非负整数")
        return value

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    @property
    def total_count(self) -> int:
        return len(self.employees)

    @property
    def max_points(self) -> int:
        return max((e["score"] for e in self.employees), default=0)

    @property
    def min_points(self) -> int:
        return min((e["score"] for e in self.employees), default=0)

    @property
    def average_points(self) -> float:
        if not self.employees:
            return 0.0
        return statistics.fmean(e["score"] for e in self.employees)

    @staticmethod
    def department_code(employee_id: str) -> str:
        """Department code is the first 2 digits of the employee ID."""
        return employee_id[:2]

    def department_statistics(self) -> dict:
        """Return {code: {"headcount": int, "ratio": float}}."""
        counts = {}
        for employee in self.employees:
            code = self.department_code(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        total = self.total_count
        return {
            code: {"headcount": count, "ratio": (count / total) if total else 0.0}
            for code, count in sorted(counts.items())
        }

    def summary_text(self) -> str:
        """Human-readable summary statistics (Chinese)."""
        if not self.employees:
            return "尚未导入员工名单。"
        imported = self.imported_at.strftime("%Y-%m-%d %H:%M:%S") if self.imported_at else "-"
        lines = [
            "员工名单统计",
            f"来源文件: {self.source_file_path}",
            f"导入时间: {imported}",
            f"总人数: {self.total_count}",
            f"参与积分 最高: {self.max_points}  最低: {self.min_points}  平均: {self.average_points:.2f}",
            "部门人数占比（按工号前两位划分）:",
        ]
        for code, info in self.department_statistics().items():
            lines.append(f"  部门 {code}: {info['headcount']} 人 ({info['ratio'] * 100:.2f}%)")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Preview and query
    # ------------------------------------------------------------------
    def preview(self, descending: bool = True, limit: int = None) -> list:
        """Top records sorted by length of employment."""
        if limit is None:
            limit = self.PREVIEW_LIMIT
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id: str):
        """Return the employee with the exact employee ID, or None."""
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
