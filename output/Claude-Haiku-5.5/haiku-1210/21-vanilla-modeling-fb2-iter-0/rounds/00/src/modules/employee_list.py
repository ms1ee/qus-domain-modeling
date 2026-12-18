"""Employee list import, statistics, preview and query."""

import os
from datetime import datetime

from utils.file_utils import FileUtils

FIELD_COUNT = 4
HEADER_FIRST_FIELDS = {"name", "姓名"}


class EmployeeImportError(Exception):
    """Raised when an employee list file has missing or malformed fields."""


def get_department_code(employee_id):
    """Department code is the first two characters (digits) of the employee ID."""
    return employee_id[:2]


def _split_fields(line):
    delimiter = "\t" if "\t" in line else ","
    return [part.strip() for part in line.split(delimiter)]


def _parse_non_negative_int(text, line_no, field_label):
    if text == "":
        raise EmployeeImportError(f"第{line_no}行：缺少“{field_label}”字段。")
    try:
        value = int(text)
    except ValueError:
        raise EmployeeImportError(
            f"第{line_no}行：“{field_label}”必须为整数，实际为“{text}”。"
        ) from None
    if value < 0:
        raise EmployeeImportError(f"第{line_no}行：“{field_label}”不能为负数。")
    return value


def parse_employee_lines(lines):
    """Parse raw file lines into employee records.

    Each record: {"name", "employee_id", "score", "tenure"}.
    Raises EmployeeImportError (with a Chinese message) on any format problem.
    """
    rows = [(no, line) for no, line in enumerate(lines, start=1) if line.strip()]
    if not rows:
        raise EmployeeImportError("文件内容为空，未导入任何员工。")
    if _split_fields(rows[0][1])[0].lower() in HEADER_FIRST_FIELDS:
        rows = rows[1:]
    if not rows:
        raise EmployeeImportError("文件只有表头，没有员工记录。")

    employees = []
    seen_ids = set()
    for line_no, line in rows:
        fields = _split_fields(line)
        while len(fields) > FIELD_COUNT and fields[-1] == "":
            fields.pop()
        if len(fields) < FIELD_COUNT:
            raise EmployeeImportError(
                f"第{line_no}行：字段缺失，每行必须包含 姓名、工号、参与积分、工龄(月) 四个字段。"
            )
        if len(fields) > FIELD_COUNT:
            raise EmployeeImportError(f"第{line_no}行：字段数量过多，每行应仅包含 4 个字段。")

        name, employee_id, points_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"第{line_no}行：缺少“姓名”字段。")
        if not employee_id:
            raise EmployeeImportError(f"第{line_no}行：缺少“工号”字段。")
        if len(employee_id) < 2 or not employee_id[:2].isdigit() or not employee_id.isalnum():
            raise EmployeeImportError(
                f"第{line_no}行：工号“{employee_id}”格式不正确（前两位应为数字，且仅包含字母或数字）。"
            )
        if employee_id in seen_ids:
            raise EmployeeImportError(f"第{line_no}行：工号“{employee_id}”重复。")
        seen_ids.add(employee_id)

        score = _parse_non_negative_int(points_text, line_no, "参与积分")
        tenure = _parse_non_negative_int(tenure_text, line_no, "工龄(月)")
        employees.append(
            {"name": name, "employee_id": employee_id, "score": score, "tenure": tenure}
        )
    return employees


class EmployeeList:
    """A loaded employee list with statistics, preview and query support."""

    def __init__(self, source_file, imported_at, employees):
        self.source_file = source_file
        self.imported_at = imported_at
        self.employees = [dict(emp) for emp in employees]
        self.total_count = len(self.employees)

    @classmethod
    def from_file(cls, path, file_utils=None):
        """Import an employee list from a CSV/text file."""
        file_utils = file_utils or FileUtils()
        try:
            lines = file_utils.read_lines(path)
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc
        employees = parse_employee_lines(lines)
        return cls(os.path.abspath(path), datetime.now(), employees)

    def get_department_stats(self):
        """Return {department_code: {"headcount": int, "proportion": float}} sorted by code."""
        counts = {}
        for emp in self.employees:
            code = get_department_code(emp["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        stats = {}
        for code in sorted(counts):
            stats[code] = {
                "headcount": counts[code],
                "proportion": counts[code] / self.total_count,
            }
        return stats

    def get_score_stats(self):
        """Return max/min/average participation points."""
        if not self.employees:
            return None
        scores = [emp["score"] for emp in self.employees]
        return {
            "max": max(scores),
            "min": min(scores),
            "avg": sum(scores) / len(scores),
        }

    def format_summary(self):
        """Human-readable summary statistics."""
        lines = [
            f"来源文件：{self.source_file}",
            f"导入时间：{self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"员工总人数：{self.total_count}",
            "部门人数占比（部门 = 工号前两位）：",
        ]
        for code, info in self.get_department_stats().items():
            lines.append(
                f"  部门 {code}: {info['headcount']} 人 ({info['proportion'] * 100:.2f}%)"
            )
        score = self.get_score_stats()
        if score:
            lines.append(
                f"参与积分分布：最大值 {score['max']} / 最小值 {score['min']} / 平均值 {score['avg']:.2f}"
            )
        return "\n".join(lines)

    def preview(self, descending=True, limit=10):
        """Return up to `limit` records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = employee_id.strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    @staticmethod
    def format_table(records):
        """Format employee records as a text table."""
        lines = ["序号 | 姓名 | 工号 | 部门 | 参与积分 | 工龄(月)"]
        for index, emp in enumerate(records, start=1):
            lines.append(
                f"{index} | {emp['name']} | {emp['employee_id']} | "
                f"{get_department_code(emp['employee_id'])} | {emp['score']} | {emp['tenure']}"
            )
        if not records:
            lines.append("（无记录）")
        return "\n".join(lines)
