"""Employee list import, validation, statistics, preview and query."""

import os
import re
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee file misses fields or has an invalid format."""


class EmployeeListManager:
    """Manages the employee list imported from a CSV/text file."""

    DELIMITER = re.compile(r"[,\t;，；]")
    INTEGER = re.compile(r"[+-]?\d+")
    DEPARTMENT_PREFIX = re.compile(r"^\d{2}")
    HEADER_NAMES = ("name", "姓名")
    PREVIEW_SIZE = 10

    def __init__(self):
        self.file_utils = FileUtils()
        self.employees = []
        self.source_file = None
        self.imported_at = None

    @staticmethod
    def department_code(employee_id):
        """Department code is the first 2 digits of the employee ID."""
        return employee_id[:2]

    def import_file(self, path):
        """Import employees from a file. Previous data is kept on failure."""
        lines = self.file_utils.read_lines(path)
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return employees

    def parse_lines(self, lines):
        """Parse raw text lines into employee dictionaries."""
        employees = []
        seen_ids = set()
        first_content_line = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue
            fields = [field.strip() for field in self.DELIMITER.split(line)]
            if first_content_line:
                first_content_line = False
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue
            employees.append(self._parse_record(fields, line_no, seen_ids))
        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录")
        return employees

    def _parse_record(self, fields, line_no, seen_ids):
        if len(fields) < 4:
            raise EmployeeImportError(
                f"第{line_no}行: 字段缺失，必须包含姓名、员工编号、参与积分、工龄(月)四个字段"
            )
        if len(fields) > 4:
            raise EmployeeImportError(f"第{line_no}行: 格式不正确，字段数量超过四个")
        name, employee_id, points_text, tenure_text = fields
        if not all(fields):
            raise EmployeeImportError(f"第{line_no}行: 存在缺失字段，请检查数据")
        if not self.DEPARTMENT_PREFIX.match(employee_id):
            raise EmployeeImportError(
                f"第{line_no}行: 员工编号格式不正确，前两位必须为数字部门代码"
            )
        if not self.INTEGER.fullmatch(points_text):
            raise EmployeeImportError(f"第{line_no}行: 参与积分必须为整数")
        if not self.INTEGER.fullmatch(tenure_text):
            raise EmployeeImportError(f"第{line_no}行: 工龄(月)必须为整数")
        points = int(points_text)
        tenure = int(tenure_text)
        if points < 0 or tenure < 0:
            raise EmployeeImportError(f"第{line_no}行: 参与积分与工龄不能为负数")
        if employee_id in seen_ids:
            raise EmployeeImportError(f"第{line_no}行: 员工编号重复 ({employee_id})")
        seen_ids.add(employee_id)
        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    def compute_summary(self):
        """Return total count, department ratios and points statistics."""
        if not self.employees:
            raise ValueError("尚未导入员工名单")
        total = len(self.employees)
        counts = Counter(self.department_code(e["employee_id"]) for e in self.employees)
        departments = {
            code: {"headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        }
        points = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "points_max": max(points),
            "points_min": min(points),
            "points_average": sum(points) / total,
        }

    def print_summary(self):
        """Print the import summary statistics."""
        summary = self.compute_summary()
        print("\n========== 名单统计摘要 ==========")
        print(f"员工总人数: {summary['total']}")
        print("部门人数及占比:")
        for code, info in summary["departments"].items():
            print(f"  部门 {code}: {info['headcount']} 人 ({info['ratio'] * 100:.2f}%)")
        print("参与积分分布:")
        print(f"  最大值: {summary['points_max']}")
        print(f"  最小值: {summary['points_min']}")
        print(f"  平均值: {summary['points_average']:.2f}")

    def preview(self, ascending=False):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[: self.PREVIEW_SIZE]

    def print_preview(self, ascending=False):
        """Print the employment-length preview."""
        if not self.employees:
            raise ValueError("尚未导入员工名单")
        order_text = "升序" if ascending else "降序"
        print(f"\n========== 工龄{order_text}预览（前{self.PREVIEW_SIZE}条）==========")
        for index, employee in enumerate(self.preview(ascending), start=1):
            print(
                f"{index:>3}. {employee['name']} | 编号: {employee['employee_id']} | "
                f"积分: {employee['score']} | 工龄: {employee['tenure']} 个月"
            )

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
