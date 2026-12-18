"""Employee list import, statistics, preview and query."""

import os
import re
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


FIELD_SPLIT_PATTERN = re.compile(r"[,\t;，；]")
HEADER_NAMES = {"name", "姓名"}


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []
        self.source_path = None

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path):
        """Import an employee list file. Returns the number of imported employees."""
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            lines = self.file_utils.read_lines(path)
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}")
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_path = path
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw text lines into employee dictionaries."""
        employees = []
        seen_ids = set()
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff")
            if not line:
                continue
            fields = [item.strip() for item in FIELD_SPLIT_PATTERN.split(line)]
            if line_no == 1 and fields and fields[0].lower() in HEADER_NAMES:
                continue
            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行缺少字段：每行必须包含姓名、工号、参与积分、在职月数四个字段"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段数量为{len(fields)}，应为4个字段"
                )
            name, employee_id, score_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少姓名字段")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行缺少工号字段")
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号前两位必须为数字（用于识别部门）"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{employee_id}")
            score = self._parse_non_negative_int(score_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)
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
            raise EmployeeImportError("文件中没有有效的员工数据")
        return employees

    @staticmethod
    def _parse_non_negative_int(text, field_name, line_no):
        if not text:
            raise EmployeeImportError(f"第{line_no}行缺少{field_name}字段")
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行{field_name}格式错误：必须为整数，实际为“{text}”")
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行{field_name}不能为负数：{value}")
        return value

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    @staticmethod
    def get_department(employee_id):
        """Department is derived from the first two digits of the employee ID."""
        return employee_id[:2]

    def get_statistics(self):
        """Return summary statistics, or None if the list is empty."""
        total = len(self.employees)
        if total == 0:
            return None
        dept_counter = Counter(self.get_department(e["employee_id"]) for e in self.employees)
        departments = {}
        for dept in sorted(dept_counter):
            count = dept_counter[dept]
            departments[dept] = {"count": count, "ratio": count / total}
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_statistics(self):
        """Print summary statistics of the employee list."""
        stats = self.get_statistics()
        if stats is None:
            print("名单为空。")
            return
        print(f"员工总人数：{stats['total']}")
        print("部门人数占比（部门取工号前两位）：")
        for dept, info in stats["departments"].items():
            print(f"  部门 {dept}: {info['count']} 人, 占比 {info['ratio'] * 100:.2f}%")
        print(
            f"参与积分分布：最高 {stats['score_max']} / 最低 {stats['score_min']} "
            f"/ 平均 {stats['score_avg']:.2f}"
        )

    # ------------------------------------------------------------------
    # Preview and query
    # ------------------------------------------------------------------
    def preview(self, order="desc", limit=10):
        """Return the top `limit` records sorted by length of employment."""
        reverse = order != "asc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)
        return ordered[:limit]

    def find_by_id(self, employee_id):
        """Return the employee with the given ID, or None."""
        target = (employee_id or "").strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
