"""Employee list import, statistics, preview and query."""

import os
import re

from utils.file_utils import FileUtils

HEADER_NAMES = {"name", "姓名"}
DELIMITER_PATTERN = re.compile(r"[,\t;，；]")
NON_NEGATIVE_INT_PATTERN = re.compile(r"^\d+$")


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


def get_department(employee_id):
    """Return the department code: the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


def format_employee_header():
    return f"{'No.':>4}  {'Name':<10} {'Employee ID':<12} {'Dept':<6} {'Points':>8} {'Tenure':>8}"


def format_employee_row(index, emp):
    return (
        f"{index:>4}  {emp['name']:<10} {emp['employee_id']:<12} "
        f"{get_department(emp['employee_id']):<6} {emp['score']:>8} {emp['tenure']:>8}"
    )


def parse_employee_lines(lines):
    """Parse raw text lines into employee dicts.

    Each record must contain: name, employee ID, participation points (integer),
    length of employment in months (integer). Raises EmployeeImportError on problems.
    """
    employees = []
    seen_ids = set()
    first_data_line = True

    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue

        if DELIMITER_PATTERN.search(line):
            parts = [p.strip() for p in DELIMITER_PATTERN.split(line)]
        else:
            parts = line.split()

        if first_data_line:
            first_data_line = False
            if parts and parts[0].lower() in HEADER_NAMES:
                continue  # optional header row

        if len(parts) < 4:
            raise EmployeeImportError(
                f"第{line_no}行缺少字段：每行必须包含 姓名、员工编号、参与积分、入职月数 四个字段。"
            )
        if len(parts) > 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：字段数量超过4个（实际 {len(parts)} 个）。"
            )
        if any(not p for p in parts):
            raise EmployeeImportError(f"第{line_no}行存在缺失字段，请检查。")

        name, employee_id, score_text, tenure_text = parts

        if not employee_id.isdigit():
            raise EmployeeImportError(f"第{line_no}行员工编号格式错误：应为数字。")
        if len(employee_id) < 2:
            raise EmployeeImportError(f"第{line_no}行员工编号位数不足（至少2位）。")
        if not NON_NEGATIVE_INT_PATTERN.match(score_text):
            raise EmployeeImportError(f"第{line_no}行参与积分格式错误：必须为非负整数。")
        if not NON_NEGATIVE_INT_PATTERN.match(tenure_text):
            raise EmployeeImportError(f"第{line_no}行入职月数格式错误：必须为非负整数。")
        if employee_id in seen_ids:
            raise EmployeeImportError(f"第{line_no}行员工编号重复：{employee_id}。")

        seen_ids.add(employee_id)
        employees.append(
            {
                "name": name,
                "employee_id": employee_id,
                "score": int(score_text),
                "tenure": int(tenure_text),
            }
        )

    if not employees:
        raise EmployeeImportError("文件中没有有效的员工记录。")
    return employees


class EmployeeManager:
    """Holds the imported employee list and provides statistics and queries."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self.source_path = None
        self.file_utils = FileUtils()

    def import_file(self, path):
        """Import an employee list file. Returns the number of records imported."""
        path = path.strip().strip('"').strip("'")
        if not os.path.isfile(path):
            raise EmployeeImportError("文件不存在或路径错误。")
        lines = self.file_utils.read_lines(path)
        employees = parse_employee_lines(lines)
        self.employees = employees
        self.source_path = path
        return len(employees)

    def has_employees(self):
        return bool(self.employees)

    def statistics(self):
        """Return summary statistics for the current employee list."""
        total = len(self.employees)
        dept_counts = {}
        for emp in self.employees:
            dept = get_department(emp["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1

        departments = {
            dept: {"count": count, "ratio": (count / total * 100) if total else 0.0}
            for dept, count in dept_counts.items()
        }

        scores = [emp["score"] for emp in self.employees]
        if scores:
            score_stats = {
                "max": max(scores),
                "min": min(scores),
                "avg": round(sum(scores) / len(scores), 2),
            }
        else:
            score_stats = {"max": 0, "min": 0, "avg": 0.0}

        return {
            "total": total,
            "departments": departments,
            "score_max": score_stats["max"],
            "score_min": score_stats["min"],
            "score_avg": score_stats["avg"],
        }

    def preview(self, descending=True):
        """Return up to 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None


def print_statistics(stats):
    """Print summary statistics in a readable form."""
    print("\n========== 员工名单统计 ==========")
    print(f"总人数：{stats['total']}")
    print("部门人数占比（部门为员工编号前两位）：")
    for dept, info in sorted(stats["departments"].items()):
        print(f"  部门 {dept}：{info['count']} 人（{info['ratio']:.2f}%）")
    print(
        f"参与积分分布 - 最大值：{stats['score_max']}，"
        f"最小值：{stats['score_min']}，平均值：{stats['score_avg']:.2f}"
    )
    print("==================================\n")
