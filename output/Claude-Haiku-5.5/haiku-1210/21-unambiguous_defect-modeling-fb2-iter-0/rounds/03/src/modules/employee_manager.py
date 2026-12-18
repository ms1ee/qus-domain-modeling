"""Employee list import, statistics, preview and query."""

import re
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class ImportFormatError(ValueError):
    """Raised when an employee list file is missing fields or is malformed."""


class EmployeeManager:
    """Manages the imported employee list.

    Each employee is represented as a dict with the keys:
    "name", "employee_id", "score" (participation points), "tenure" (months).
    """

    PREVIEW_SIZE = 10
    HEADER_NAMES = {"name", "姓名"}
    FIELD_SPLIT_PATTERN = re.compile(r"[,，\t]")

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []
        self.source_file = None
        self.imported_at = None

    # ----- Import ---------------------------------------------------------

    def import_file(self, path):
        """Import an employee list from a CSV/text file and return the records."""
        text = self.file_utils.read_text(path)
        employees = self.parse_text(text)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return employees

    def parse_text(self, text):
        """Parse CSV/text content. Raises ImportFormatError on any invalid record."""
        records = []
        seen_ids = set()
        first_data_line = True
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            fields = [field.strip() for field in self.FIELD_SPLIT_PATTERN.split(line)]
            if first_data_line:
                first_data_line = False
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue  # Optional header row.
            if len(fields) != 4:
                raise ImportFormatError(
                    f"导入失败：第{line_no}行格式错误，应包含4个字段"
                    f"（姓名、工号、参与积分、在职月数），实际包含{len(fields)}个字段。导入已终止。"
                )
            name, employee_id, points_text, tenure_text = fields
            if not name:
                raise ImportFormatError(f"导入失败：第{line_no}行缺少姓名字段。导入已终止。")
            if not employee_id:
                raise ImportFormatError(f"导入失败：第{line_no}行缺少工号字段。导入已终止。")
            if not employee_id.isdigit() or len(employee_id) < 2:
                raise ImportFormatError(
                    f"导入失败：第{line_no}行工号“{employee_id}”格式错误，工号应为至少2位数字。导入已终止。"
                )
            if employee_id in seen_ids:
                raise ImportFormatError(f"导入失败：第{line_no}行工号“{employee_id}”重复。导入已终止。")
            score = self._parse_non_negative_int(points_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)
            seen_ids.add(employee_id)
            records.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })
        if not records:
            raise ImportFormatError("导入失败：文件中没有有效的员工记录。导入已终止。")
        return records

    @staticmethod
    def _parse_non_negative_int(value, field_label, line_no):
        if not value:
            raise ImportFormatError(f"导入失败：第{line_no}行缺少{field_label}字段。导入已终止。")
        try:
            number = int(value)
        except ValueError:
            raise ImportFormatError(
                f"导入失败：第{line_no}行的{field_label}“{value}”不是有效整数。导入已终止。"
            )
        if number < 0:
            raise ImportFormatError(f"导入失败：第{line_no}行的{field_label}不能为负数。导入已终止。")
        return number

    # ----- Statistics -----------------------------------------------------

    @staticmethod
    def department_of(employee_id):
        """Department code is derived from the first 2 digits of the employee ID."""
        return employee_id[:2]

    def summarize(self):
        """Return summary statistics, or None when no list is loaded."""
        if not self.employees:
            return None
        total = len(self.employees)
        counts = Counter(self.department_of(e["employee_id"]) for e in self.employees)
        departments = [
            {"code": code, "headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        ]
        points = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(points),
            "min_points": min(points),
            "avg_points": sum(points) / total,
        }

    def format_summary(self):
        """Return a human-readable summary of the loaded list."""
        summary = self.summarize()
        if summary is None:
            return "尚未导入员工名单。"
        lines = [
            "========== 员工名单统计 ==========",
            f"数据来源: {self.source_file}",
            f"导入时间: {self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"员工总人数: {summary['total']}",
            "部门人数及占比（部门代码为工号前两位）:",
        ]
        for department in summary["departments"]:
            lines.append(
                f"  部门 {department['code']}: {department['headcount']} 人 "
                f"({department['ratio']:.2%})"
            )
        lines.append(
            f"参与积分分布 - 最高: {summary['max_points']}  "
            f"最低: {summary['min_points']}  平均: {summary['avg_points']:.2f}"
        )
        lines.append("==================================")
        return "\n".join(lines)

    # ----- Preview and query ----------------------------------------------

    def preview(self, order="desc"):
        """Return the top 10 records sorted by length of employment."""
        if order not in ("asc", "desc"):
            raise ValueError("排序方式必须为 asc 或 desc。")
        ranked = sorted(self.employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ranked[: self.PREVIEW_SIZE]

    def query(self, employee_id):
        """Return the employee with the given ID, or None if not found."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
