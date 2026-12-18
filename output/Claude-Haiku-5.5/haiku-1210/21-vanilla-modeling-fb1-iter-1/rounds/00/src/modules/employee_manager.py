"""Employee list import, summary statistics, preview and query."""

import datetime
import os
import re
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(ValueError):
    """Raised when the employee file is missing fields or has an incorrect format."""


HEADER_NAME_WORDS = {"name", "姓名"}
HEADER_POINT_WORDS = {"points", "participation points", "积分", "参与积分"}
FIELD_SPLIT_PATTERN = re.compile(r"[,，\t]")
DEPARTMENT_PATTERN = re.compile(r"^\d{2}")


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self._file_utils = FileUtils()
        self.employees = []
        self.source_file_path = None
        self.imported_at = None

    # ------------------------------------------------------------------ import
    def load_from_file(self, path):
        """Import employees from a CSV/text file. The import is all-or-nothing."""
        lines = self._file_utils.read_lines(path)
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file_path = os.path.abspath(path)
        self.imported_at = datetime.datetime.now()
        return employees

    def parse_lines(self, lines):
        """Parse text lines into employee dicts. Raises EmployeeImportError on any problem."""
        employees = []
        seen_ids = set()
        first_line = True

        for line_no, raw in enumerate(lines, 1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue

            fields = self._split_fields(line)

            if first_line:
                first_line = False
                if self._is_header(fields):
                    continue

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行缺少必要字段：每行必须包含姓名、工号、参与积分、在职月数（共4个字段）。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段数量超过4个，请检查分隔符和内容。"
                )

            name, employee_id, points_text, tenure_text = fields

            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少姓名字段。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行缺少工号字段。")
            if not points_text:
                raise EmployeeImportError(f"第{line_no}行缺少参与积分字段。")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行缺少在职月数字段。")

            if not DEPARTMENT_PATTERN.match(employee_id):
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号必须以两位数字开头（用于解析部门）。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{employee_id}。")
            seen_ids.add(employee_id)

            points = self._parse_non_negative_int(points_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line or "，" in line or "\t" in line:
            return [f.strip() for f in FIELD_SPLIT_PATTERN.split(line)]
        return line.split()

    @staticmethod
    def _is_header(fields):
        if len(fields) < 3:
            return False
        return (
            fields[0].strip().lower() in HEADER_NAME_WORDS
            or fields[2].strip().lower() in HEADER_POINT_WORDS
        )

    @staticmethod
    def _parse_non_negative_int(text, label, line_no):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行{label}格式错误：必须为整数，当前值为“{text}”。")
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行{label}格式错误：不能为负数。")
        return value

    # ------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee_id):
        return employee_id[:2]

    def department_counts(self, employees=None):
        employees = self.employees if employees is None else employees
        return Counter(self.department_of(e["employee_id"]) for e in employees)

    def print_summary(self, employees=None):
        employees = self.employees if employees is None else employees
        if not employees:
            print("当前没有员工数据，请先导入员工名单。")
            return

        total = len(employees)
        print("\n=== 员工名单统计 ===")
        print(f"员工总人数：{total}")

        print("\n部门人数及占比（部门取工号前两位）：")
        counts = self.department_counts(employees)
        for dept in sorted(counts):
            count = counts[dept]
            print(f"  部门 {dept}: {count} 人 ({count / total:.2%})")

        scores = [e["score"] for e in employees]
        print("\n参与积分分布：")
        print(f"  最大值：{max(scores)}")
        print(f"  最小值：{min(scores)}")
        print(f"  平均值：{sum(scores) / total:.2f}")

    # ---------------------------------------------------------- preview/query
    def preview(self, order="desc", employees=None):
        """Return the top 10 records sorted by length of employment."""
        employees = self.employees if employees is None else employees
        descending = order != "asc"
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:self.PREVIEW_SIZE]

    def print_preview(self, order="desc", employees=None):
        records = self.preview(order, employees)
        if not records:
            print("当前没有员工数据，请先导入员工名单。")
            return
        label = "降序" if order != "asc" else "升序"
        print(f"\n=== 工龄排序预览（前{len(records)}条，{label}） ===")
        self._print_table(records)

    def query_by_id(self, employee_id, employees=None):
        """Exact employee ID lookup. Returns the employee dict or None."""
        employees = self.employees if employees is None else employees
        for employee in employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None

    def print_query_result(self, employee_id, employees=None):
        employee = self.query_by_id(employee_id, employees)
        if employee is None:
            print(f"未找到工号为 {employee_id} 的员工。")
            return
        print("\n=== 员工查询结果 ===")
        self._print_table([employee])

    @staticmethod
    def _print_table(records):
        header = f"{'No.':<5}{'Name':<12}{'Employee ID':<14}{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}"
        print(header)
        print("-" * len(header))
        for idx, emp in enumerate(records, 1):
            print(
                f"{idx:<5}{emp['name']:<12}{emp['employee_id']:<14}"
                f"{emp['employee_id'][:2]:<6}{emp['score']:<8}{emp['tenure']:<10}"
            )
