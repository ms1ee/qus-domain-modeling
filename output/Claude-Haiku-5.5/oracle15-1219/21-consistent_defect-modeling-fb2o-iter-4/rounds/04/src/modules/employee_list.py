import os
from datetime import datetime
from collections import OrderedDict

from modules.statistics_tests import mean
from utils.file_utils import FileUtils

PREVIEW_SIZE = 10
HEADER_NAME_KEYS = {"name", "姓名"}
HEADER_POINTS_KEYS = {"points", "participation_points", "score", "积分", "参与积分"}


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported; the message is in Chinese."""


class EmployeeListManager:
    """Imports, summarizes, previews, and queries the employee list."""

    def __init__(self):
        self._file_utils = FileUtils()
        self.employees = []
        self.source_file = None
        self.imported_at = None

    def import_file(self, path):
        """Import employees from a CSV/text file. Raises EmployeeImportError on failure."""
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            text = self._file_utils.read_text(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}")

        employees = self.parse_text(text)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return employees

    def parse_text(self, text):
        """Parse text content into employee dicts with keys name, employee_id, score, tenure."""
        employees = []
        first_content_line = True
        for lineno, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip()
            if not line:
                continue

            if "," in line:
                fields = [f.strip() for f in line.split(",")]
            elif "\t" in line:
                fields = [f.strip() for f in line.split("\t")]
            else:
                fields = line.split()

            if first_content_line:
                first_content_line = False
                if self._is_header(fields):
                    continue

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：字段缺失（需要4个字段：姓名、工号、参与积分、工龄月数，"
                    f"实际为{len(fields)}个字段）。导入已终止。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：字段过多（需要4个字段，实际为{len(fields)}个字段）。导入已终止。"
                )

            name, employee_id, points_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{lineno}行格式错误：姓名字段缺失。导入已终止。")
            if not employee_id:
                raise EmployeeImportError(f"第{lineno}行格式错误：工号字段缺失。导入已终止。")
            if len(employee_id) < 2:
                raise EmployeeImportError(f"第{lineno}行格式错误：工号至少需要2位。导入已终止。")
            if not points_text:
                raise EmployeeImportError(f"第{lineno}行格式错误：参与积分字段缺失。导入已终止。")
            if not tenure_text:
                raise EmployeeImportError(f"第{lineno}行格式错误：工龄月数字段缺失。导入已终止。")

            points = self._parse_int(points_text, lineno, "参与积分")
            tenure = self._parse_int(tenure_text, lineno, "工龄月数")
            if tenure < 0:
                raise EmployeeImportError(f"第{lineno}行格式错误：工龄月数不能为负数。导入已终止。")

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。导入已终止。")
        return employees

    @staticmethod
    def _is_header(fields):
        if len(fields) < 3:
            return False
        return fields[0].lower() in HEADER_NAME_KEYS or fields[2].lower() in HEADER_POINTS_KEYS

    @staticmethod
    def _parse_int(value, lineno, field_label):
        try:
            return int(value)
        except ValueError:
            raise EmployeeImportError(
                f"第{lineno}行格式错误：{field_label}必须为整数，实际为“{value}”。导入已终止。"
            )

    def summary_text(self):
        """Summary statistics: total count, department headcount ratios, points distribution."""
        if not self.employees:
            return "尚未导入员工名单。"

        total = len(self.employees)
        dept_counts = OrderedDict()
        for dept in sorted({e["employee_id"][:2] for e in self.employees}):
            dept_counts[dept] = 0
        for emp in self.employees:
            dept_counts[emp["employee_id"][:2]] += 1

        scores = [e["score"] for e in self.employees]
        lines = [
            "=== 员工名单统计 ===",
            f"员工总数：{total}",
            "部门人数占比：",
        ]
        for dept, count in dept_counts.items():
            lines.append(f"  部门 {dept}：{count} 人（{count / total * 100:.2f}%）")
        lines.append("参与积分分布：")
        lines.append(f"  最大值：{max(scores)}")
        lines.append(f"  最小值：{min(scores)}")
        lines.append(f"  平均值：{mean(scores):.2f}")
        return "\n".join(lines)

    def preview(self, descending=False):
        """Top 10 records sorted by length of employment (ascending by default)."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = employee_id.strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None
