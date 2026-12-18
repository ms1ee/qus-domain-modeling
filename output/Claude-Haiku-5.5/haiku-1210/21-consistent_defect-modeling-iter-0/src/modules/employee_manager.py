"""Employee list import, statistics, preview and query."""

import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from utils.file_utils import FileUtils

INT_PATTERN = re.compile(r"^[+-]?\d+$")
ID_PATTERN = re.compile(r"^[0-9A-Za-z]{2,}$")


class EmployeeImportError(Exception):
    """Raised when an employee file cannot be imported."""


@dataclass
class Employee:
    """A single employee record."""

    name: str
    employee_id: str
    participation_points: int
    length_of_employment: int

    @property
    def department(self) -> str:
        """Department code parsed from the first 2 characters of the employee ID."""
        return self.employee_id[:2]

    def to_record(self) -> dict:
        """Convert to the dict format consumed by the lottery engine."""
        return {
            "name": self.name,
            "employee_id": self.employee_id,
            "score": self.participation_points,
            "tenure": self.length_of_employment,
        }


class EmployeeList:
    """A collection of imported employees with statistics helpers."""

    def __init__(self, source_file: str = "", employees: Optional[list] = None,
                 imported_at: Optional[datetime] = None):
        self.source_file = source_file
        self.imported_at = imported_at or datetime.now()
        self.employees = list(employees or [])

    def total_count(self) -> int:
        return len(self.employees)

    def department_ratios(self) -> list:
        """Return a list of (department, headcount, ratio) sorted by department code."""
        total = self.total_count()
        counts = {}
        for emp in self.employees:
            counts[emp.department] = counts.get(emp.department, 0) + 1
        result = []
        for dept in sorted(counts):
            ratio = counts[dept] / total if total else 0.0
            result.append((dept, counts[dept], ratio))
        return result

    def points_stats(self) -> tuple:
        """Return (max, min, average) of participation points."""
        if not self.employees:
            return (0, 0, 0.0)
        points = [e.participation_points for e in self.employees]
        return (max(points), min(points), sum(points) / len(points))

    def preview(self, descending: bool = False, limit: int = 10) -> list:
        """Top N records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e.length_of_employment,
                         reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id: str) -> Optional[Employee]:
        """Precise query by employee ID."""
        for emp in self.employees:
            if emp.employee_id == employee_id:
                return emp
        return None

    def to_records(self) -> list:
        return [emp.to_record() for emp in self.employees]

    def format_statistics(self) -> list:
        lines = [f"员工总数: {self.total_count()} 人", "部门人数占比:"]
        for dept, count, ratio in self.department_ratios():
            lines.append(f"  部门 {dept}: {count} 人 ({ratio:.2%})")
        max_p, min_p, avg_p = self.points_stats()
        lines.append("参与积分分布:")
        lines.append(f"  最高: {max_p}  最低: {min_p}  平均: {avg_p:.2f}")
        return lines


class EmployeeManager:
    """Imports employee lists from CSV/text files."""

    def __init__(self, file_utils: Optional[FileUtils] = None):
        self._file_utils = file_utils or FileUtils()

    def load_from_file(self, path: str) -> EmployeeList:
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}，导入已终止。")
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}，导入已终止。")
        employees = self.parse_lines(lines)
        return EmployeeList(os.path.abspath(path), employees)

    def parse_lines(self, lines: list) -> list:
        records = []
        seen_ids = set()
        is_first = True
        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff")
            if not line:
                continue
            fields = self._split_fields(line)
            if is_first:
                is_first = False
                # Optional header line: 3rd and 4th fields are not integers.
                if (len(fields) == 4 and not INT_PATTERN.match(fields[2])
                        and not INT_PATTERN.match(fields[3])):
                    continue
            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{lineno}行字段缺失：需要包含姓名、工号、参与积分、在职月数四个字段，导入已终止。")
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：字段数量超过四个（姓名、工号、参与积分、在职月数），导入已终止。")
            name, emp_id, points_text, tenure_text = fields
            if not all(fields):
                raise EmployeeImportError(
                    f"第{lineno}行存在缺失字段：姓名、工号、参与积分、在职月数均不能为空，导入已终止。")
            if not ID_PATTERN.match(emp_id):
                raise EmployeeImportError(
                    f"第{lineno}行工号格式错误：'{emp_id}'（工号须为至少2位的字母或数字），导入已终止。")
            if not INT_PATTERN.match(points_text) or int(points_text) < 0:
                raise EmployeeImportError(
                    f"第{lineno}行参与积分格式错误：'{points_text}'（须为非负整数），导入已终止。")
            if not INT_PATTERN.match(tenure_text) or int(tenure_text) < 0:
                raise EmployeeImportError(
                    f"第{lineno}行在职月数格式错误：'{tenure_text}'（须为非负整数），导入已终止。")
            if emp_id in seen_ids:
                raise EmployeeImportError(
                    f"第{lineno}行工号重复：'{emp_id}'，导入已终止。")
            seen_ids.add(emp_id)
            records.append(Employee(name, emp_id, int(points_text), int(tenure_text)))
        if not records:
            raise EmployeeImportError("文件中没有有效的员工数据，导入已终止。")
        return records

    @staticmethod
    def _split_fields(line: str) -> list:
        if "\t" in line:
            parts = line.split("\t")
        elif ";" in line:
            parts = line.split(";")
        else:
            parts = line.replace("，", ",").split(",")
        return [p.strip() for p in parts]
