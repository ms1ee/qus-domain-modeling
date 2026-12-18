"""Employee list import, statistics, preview and query."""

import os
from collections import Counter

from utils.file_utils import FileUtils

HEADER_KEYWORDS = {"name", "姓名"}
PREVIEW_SIZE = 10


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


def department_of(employee_id):
    """Department code is the first two characters of the employee ID."""
    return str(employee_id)[:2]


def _split_fields(line):
    normalized = line.replace("，", ",")
    if "," in normalized:
        parts = normalized.split(",")
    elif "\t" in normalized:
        parts = normalized.split("\t")
    else:
        parts = normalized.split()
    return [part.strip() for part in parts]


def _parse_non_negative_int(text, field_label, lineno):
    try:
        value = int(text)
    except ValueError:
        raise EmployeeImportError(f"第{lineno}行格式错误：{field_label}必须为整数，实际为“{text}”")
    if value < 0:
        raise EmployeeImportError(f"第{lineno}行格式错误：{field_label}不能为负数")
    return value


def _parse_fields(fields, lineno):
    if len(fields) < 4:
        raise EmployeeImportError(
            f"第{lineno}行格式错误：应包含姓名、员工编号、参与积分、工龄四个字段，"
            f"实际仅有{len(fields)}个字段（字段缺失）"
        )
    if len(fields) > 4:
        raise EmployeeImportError(
            f"第{lineno}行格式错误：应包含四个字段，实际有{len(fields)}个字段"
        )
    name, emp_id, score_text, tenure_text = fields
    if not name:
        raise EmployeeImportError(f"第{lineno}行缺少姓名字段")
    if not emp_id:
        raise EmployeeImportError(f"第{lineno}行缺少员工编号字段")
    if len(emp_id) < 2:
        raise EmployeeImportError(f"第{lineno}行格式错误：员工编号至少需要2位字符")
    if not score_text:
        raise EmployeeImportError(f"第{lineno}行缺少参与积分字段")
    if not tenure_text:
        raise EmployeeImportError(f"第{lineno}行缺少工龄字段")
    score = _parse_non_negative_int(score_text, "参与积分", lineno)
    tenure = _parse_non_negative_int(tenure_text, "工龄（月）", lineno)
    return {
        "name": name,
        "employee_id": emp_id,
        "score": score,
        "tenure": tenure,
    }


def parse_employee_lines(lines):
    """Parse raw text lines into a list of employee dicts.

    Raises EmployeeImportError on any missing field or invalid format.
    """
    employees = []
    seen_ids = set()
    first_record = True
    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        fields = _split_fields(line)
        if first_record:
            first_record = False
            if fields and fields[0].lower() in HEADER_KEYWORDS:
                continue
        employee = _parse_fields(fields, lineno)
        if employee["employee_id"] in seen_ids:
            raise EmployeeImportError(f"第{lineno}行：员工编号 {employee['employee_id']} 重复")
        seen_ids.add(employee["employee_id"])
        employees.append(employee)
    if not employees:
        raise EmployeeImportError("名单为空，未找到有效的员工记录")
    return employees


def format_statistics(employees):
    """Build summary statistics lines for the employee list."""
    total = len(employees)
    counts = Counter(department_of(e["employee_id"]) for e in employees)
    scores = [e["score"] for e in employees]
    lines = [
        "=== 名单统计 ===",
        f"员工总数：{total}",
        "部门人数占比（部门取员工编号前两位）：",
    ]
    for dept in sorted(counts):
        count = counts[dept]
        lines.append(f"  部门 {dept}: {count} 人 ({count / total * 100:.2f}%)")
    lines.append(f"参与积分 最大值：{max(scores)}")
    lines.append(f"参与积分 最小值：{min(scores)}")
    lines.append(f"参与积分 平均值：{sum(scores) / total:.2f}")
    return lines


def preview_employees(employees, descending=False):
    """Return top 10 records sorted by length of employment."""
    ordered = sorted(employees, key=lambda e: e["tenure"], reverse=descending)
    return ordered[:PREVIEW_SIZE]


def find_employee_by_id(employees, employee_id):
    """Return the employee with the exact ID, or None."""
    target = str(employee_id).strip()
    for employee in employees:
        if employee["employee_id"] == target:
            return employee
    return None


def format_employee_row(index, employee):
    return (
        f"{index:>3}. 姓名：{employee['name']}  编号：{employee['employee_id']}  "
        f"部门：{department_of(employee['employee_id'])}  "
        f"参与积分：{employee['score']}  工龄：{employee['tenure']}个月"
    )


class EmployeeManager:
    """Holds the currently loaded employee list."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self.employees = []

    def is_loaded(self):
        return bool(self.employees)

    def load_file(self, path):
        """Import an employee list. On failure, the previous list is kept."""
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, ValueError) as error:
            raise EmployeeImportError(f"无法读取文件：{error}") from error
        employees = parse_employee_lines(lines)
        self.employees = employees
        return employees
