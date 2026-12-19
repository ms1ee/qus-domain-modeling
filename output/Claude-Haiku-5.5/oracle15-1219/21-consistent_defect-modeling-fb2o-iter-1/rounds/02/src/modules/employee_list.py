"""Employee list management: import, statistics, preview and query."""

import os
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported."""


@dataclass
class Employee:
    """A single employee record."""

    name: str
    employee_id: str
    participation_points: int
    length_of_employment: int

    @property
    def department(self):
        """Department code parsed from the first two digits of the employee ID."""
        return self.employee_id[:2]


class EmployeeList:
    """Holds an imported employee list and provides management operations."""

    HEADER_NAMES = {"name", "姓名"}
    PREVIEW_SIZE = 10
    DELIMITER_PATTERN = re.compile(r"[,\t;]")
    INTEGER_PATTERN = re.compile(r"\d+")

    def __init__(self):
        self.source_file_path = None
        self.imported_at = None
        self._employees = []

    @property
    def employees(self):
        """Return a copy of the employee records."""
        return list(self._employees)

    @property
    def total_count(self):
        """Total number of employees."""
        return len(self._employees)

    def import_from_file(self, path):
        """Import employees from a CSV/text file.

        Expected fields per line: name, employee ID, participation points, length of employment (months).
        Returns the number of imported employees. Raises EmployeeImportError on any format problem.
        """
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            text = FileUtils().read_text(path)
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc

        parsed = []
        seen_ids = set()
        first_record = True
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip().lstrip("\ufeff").strip()
            if not line:
                continue
            fields = [item.strip() for item in self.DELIMITER_PATTERN.split(line)]
            if first_record and self._is_header(fields):
                first_record = False
                continue
            first_record = False

            employee = self._parse_fields(fields, line_no)
            if employee.employee_id in seen_ids:
                raise EmployeeImportError(f"第 {line_no} 行：工号 {employee.employee_id} 重复")
            seen_ids.add(employee.employee_id)
            parsed.append(employee)

        if not parsed:
            raise EmployeeImportError("文件中没有有效的员工记录")

        self._employees = parsed
        self.source_file_path = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(parsed)

    def _is_header(self, fields):
        """Detect an optional header row."""
        return len(fields) >= 1 and fields[0].lower() in self.HEADER_NAMES

    def _parse_fields(self, fields, line_no):
        """Validate and convert one record."""
        if len(fields) < 4:
            raise EmployeeImportError(
                f"第 {line_no} 行：字段缺失，应包含姓名、工号、参与积分、工龄（月）四个字段"
            )
        if len(fields) > 4:
            raise EmployeeImportError(f"第 {line_no} 行：字段数量过多，应仅包含四个字段")

        name, employee_id, points_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"第 {line_no} 行：姓名字段缺失")
        if not employee_id:
            raise EmployeeImportError(f"第 {line_no} 行：工号字段缺失")
        if len(employee_id) < 2:
            raise EmployeeImportError(f"第 {line_no} 行：工号格式不正确（至少需要2位）")

        points = self._parse_non_negative_int(points_text, "参与积分", line_no)
        tenure = self._parse_non_negative_int(tenure_text, "工龄（月）", line_no)
        return Employee(
            name=name,
            employee_id=employee_id,
            participation_points=points,
            length_of_employment=tenure,
        )

    def _parse_non_negative_int(self, text, label, line_no):
        """Parse a non-negative integer field."""
        if not text:
            raise EmployeeImportError(f"第 {line_no} 行：{label}字段缺失")
        if not self.INTEGER_PATTERN.fullmatch(text):
            raise EmployeeImportError(f"第 {line_no} 行：{label}必须为非负整数，实际为「{text}」")
        return int(text)

    def get_summary(self):
        """Return summary statistics as a dictionary."""
        total = len(self._employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "points_max": 0,
                "points_min": 0,
                "points_avg": 0.0,
            }
        counts = Counter(emp.department for emp in self._employees)
        departments = {
            code: {"headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        }
        points = [emp.participation_points for emp in self._employees]
        return {
            "total": total,
            "departments": departments,
            "points_max": max(points),
            "points_min": min(points),
            "points_avg": round(sum(points) / total, 2),
        }

    def print_summary(self):
        """Print summary statistics to the terminal."""
        if not self._employees:
            print("尚未导入员工名单。")
            return
        summary = self.get_summary()
        print("\n===== 员工名单统计 =====")
        print(f"员工总人数：{summary['total']}")
        print("部门人数及占比（工号前两位为部门代码）：")
        for code, info in summary["departments"].items():
            print(f"  部门 {code}: {info['headcount']} 人 ({info['ratio'] * 100:.2f}%)")
        print("参与积分分布：")
        print(f"  最大值：{summary['points_max']}")
        print(f"  最小值：{summary['points_min']}")
        print(f"  平均值：{summary['points_avg']}")
        print()

    def preview(self, ascending=True):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(
            self._employees,
            key=lambda emp: emp.length_of_employment,
            reverse=not ascending,
        )
        return ordered[: self.PREVIEW_SIZE]

    def print_preview(self, ascending=True):
        """Print the top 10 records sorted by length of employment."""
        if not self._employees:
            print("尚未导入员工名单。")
            return
        order_label = "升序" if ascending else "降序"
        print(f"\n===== 工龄排序预览（{order_label}，前10条） =====")
        for index, emp in enumerate(self.preview(ascending), start=1):
            print(
                f"{index:>2}. {emp.name} | 工号 {emp.employee_id} | 部门 {emp.department} | "
                f"积分 {emp.participation_points} | 工龄 {emp.length_of_employment} 个月"
            )
        print()

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = employee_id.strip()
        for emp in self._employees:
            if emp.employee_id == target:
                return emp
        return None

    def to_engine_records(self):
        """Convert employees to the dictionaries expected by LotteryEngine."""
        return [
            {
                "name": emp.name,
                "employee_id": emp.employee_id,
                "score": emp.participation_points,
                "tenure": emp.length_of_employment,
            }
            for emp in self._employees
        ]
