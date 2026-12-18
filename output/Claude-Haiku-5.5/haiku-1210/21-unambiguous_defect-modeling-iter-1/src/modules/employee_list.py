"""Employee list import, statistics, preview and query."""

import os
import re
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list file is missing fields or has an invalid format."""


def _is_int(text):
    return re.fullmatch(r"[+-]?\d+", text or "") is not None


class EmployeeList:
    """Holds the imported employee list and provides statistics and queries."""

    PREVIEW_SIZE = 10
    SEPARATOR_PATTERN = r"[,\t;，]"

    def __init__(self):
        self.source_file = None
        self.imported_at = None
        self.employees = []
        self._index = {}

    @property
    def total_count(self):
        return len(self.employees)

    def is_loaded(self):
        return bool(self.employees)

    def import_file(self, path):
        """Import an employee CSV/text file. Returns the number of imported employees."""
        lines = FileUtils().read_text_lines(path)
        employees = self.parse_lines(lines)
        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        self.employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        self._index = {e["employee_id"]: e for e in employees}
        return len(employees)

    @classmethod
    def parse_lines(cls, lines):
        """Parse raw text lines into employee dicts. Raises EmployeeImportError on any problem."""
        employees = []
        seen_ids = set()
        first_data_line = True
        for line_no, raw in enumerate(lines, 1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue
            fields = [f.strip() for f in re.split(cls.SEPARATOR_PATTERN, line)]
            if first_data_line:
                first_data_line = False
                # Skip a header row such as "name,employee_id,points,tenure".
                if len(fields) >= 3 and not _is_int(fields[2]) and (
                        len(fields) < 4 or not _is_int(fields[3])):
                    continue
            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段缺失（需要包含姓名、员工编号、参与积分、工龄共4个字段）。")
            if len(fields) > 4:
                raise EmployeeImportError(f"第{line_no}行格式错误：字段过多（应为4个字段）。")

            name, employee_id, points_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{line_no}行：缺少姓名字段。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行：缺少员工编号字段。")
            if not re.fullmatch(r"\d{2}[A-Za-z0-9]*", employee_id):
                raise EmployeeImportError(
                    f"第{line_no}行：员工编号格式错误（前两位必须为数字，用于解析部门）。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行：员工编号 {employee_id} 重复。")
            if not points_text:
                raise EmployeeImportError(f"第{line_no}行：缺少参与积分字段。")
            if not _is_int(points_text) or int(points_text) < 0:
                raise EmployeeImportError(f"第{line_no}行：参与积分必须为非负整数。")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行：缺少工龄字段。")
            if not _is_int(tenure_text) or int(tenure_text) < 0:
                raise EmployeeImportError(f"第{line_no}行：工龄（月）必须为非负整数。")

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": int(points_text),
                "tenure": int(tenure_text),
                "department": employee_id[:2],
            })
        return employees

    def get_department_stats(self):
        """Return department headcount and proportion (department = first 2 digits of ID)."""
        counts = {}
        for e in self.employees:
            counts[e["department"]] = counts.get(e["department"], 0) + 1
        total = self.total_count
        return [
            {"code": code, "headcount": count, "proportion": count / total if total else 0.0}
            for code, count in sorted(counts.items())
        ]

    def get_score_stats(self):
        scores = [e["score"] for e in self.employees]
        if not scores:
            return {"max": 0, "min": 0, "avg": 0.0}
        return {"max": max(scores), "min": min(scores), "avg": sum(scores) / len(scores)}

    def get_summary(self):
        return {
            "total": self.total_count,
            "departments": self.get_department_stats(),
            "scores": self.get_score_stats(),
        }

    def format_summary(self):
        summary = self.get_summary()
        lines = [
            "===== 名单统计摘要 =====",
            f"来源文件: {self.source_file}",
            f"导入时间: {self.imported_at.strftime('%Y-%m-%d %H:%M:%S') if self.imported_at else '-'}",
            f"总人数: {summary['total']}",
            "部门人数与占比（按员工编号前两位）:",
        ]
        for dept in summary["departments"]:
            lines.append(
                f"  部门 {dept['code']}: 人数 {dept['headcount']}, 占比 {dept['proportion'] * 100:.2f}%")
        scores = summary["scores"]
        lines.append(
            f"参与积分分布: 最高 {scores['max']}, 最低 {scores['min']}, 平均 {scores['avg']:.2f}")
        return "\n".join(lines)

    def preview(self, order="asc"):
        """Return up to 10 records sorted by length of employment ('asc' or 'desc')."""
        if order not in ("asc", "desc"):
            raise ValueError("排序方式必须为 asc 或 desc。")
        ordered = sorted(self.employees,
                         key=lambda e: (e["tenure"], e["employee_id"]),
                         reverse=(order == "desc"))
        return [dict(e) for e in ordered[:self.PREVIEW_SIZE]]

    def find_by_id(self, employee_id):
        """Return a copy of the employee with the given ID, or None."""
        employee = self._index.get((employee_id or "").strip())
        return dict(employee) if employee else None
