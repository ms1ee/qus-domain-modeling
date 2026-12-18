"""Employee list import, statistics, preview and query."""

import os
import re
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


_SPLIT_PATTERN = re.compile(r"[,，\t]")


def _is_int(text):
    try:
        int(text)
        return True
    except ValueError:
        return False


class EmployeeManager:
    """Manages the imported employee list.

    Each employee is stored as a dict with keys:
    "name", "employee_id", "score" (participation points), "tenure" (months).
    """

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self.employees = []
        self.source_file_path = None
        self.imported_at = None

    def import_file(self, path):
        """Import a CSV/text file. Raises EmployeeImportError on any problem."""
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc

        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file_path = path
        self.imported_at = datetime.now()
        return [dict(e) for e in employees]

    def parse_lines(self, lines):
        """Parse raw lines in the form: name, employee ID, points, tenure (months)."""
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = [part.strip() for part in _SPLIT_PATTERN.split(line)]

            if first_record:
                first_record = False
                if (
                    len(parts) >= 3
                    and parts[0].lower() in ("name", "姓名")
                    and not _is_int(parts[2])
                ):
                    continue  # optional header row

            if len(parts) < 4:
                raise EmployeeImportError(
                    f"第 {line_no} 行格式错误：应包含姓名、工号、积分、工龄四个字段，"
                    f"实际检测到 {len(parts)} 个字段。"
                )

            name, employee_id, points_text, tenure_text = parts[0], parts[1], parts[2], parts[3]
            if not name:
                raise EmployeeImportError(f"第 {line_no} 行缺少姓名字段。")
            if not employee_id:
                raise EmployeeImportError(f"第 {line_no} 行缺少工号字段。")
            if len(employee_id) < 2:
                raise EmployeeImportError(f"第 {line_no} 行工号格式错误：工号至少需要 2 位。")
            points = self._parse_non_negative_int(points_text, line_no, "积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄（月）")

            if employee_id in seen_ids:
                raise EmployeeImportError(f"第 {line_no} 行工号重复：{employee_id}。")
            seen_ids.add(employee_id)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("名单为空，没有可导入的员工记录。")
        return employees

    @staticmethod
    def _parse_non_negative_int(text, line_no, label):
        if not text:
            raise EmployeeImportError(f"第 {line_no} 行缺少{label}字段。")
        try:
            value = int(text)
        except ValueError as exc:
            raise EmployeeImportError(f"第 {line_no} 行{label}必须为整数：{text}。") from exc
        if value < 0:
            raise EmployeeImportError(f"第 {line_no} 行{label}不能为负数：{text}。")
        return value

    @staticmethod
    def get_department(employee_id):
        """Department code is the first two digits of the employee ID."""
        return str(employee_id)[:2]

    def build_summary(self):
        """Return summary statistics text for the imported list."""
        if not self.employees:
            return "名单为空。"
        total = len(self.employees)
        counts = Counter(self.get_department(e["employee_id"]) for e in self.employees)
        points = [e["score"] for e in self.employees]

        lines = [
            f"名单总人数：{total}",
            "部门人数占比：",
        ]
        for code in sorted(counts):
            ratio = counts[code] / total * 100
            lines.append(f"  部门 {code}：{counts[code]} 人（{ratio:.2f}%）")
        lines.append("参与积分分布：")
        lines.append(f"  最高值：{max(points)}")
        lines.append(f"  最低值：{min(points)}")
        lines.append(f"  平均值：{sum(points) / total:.2f}")
        return "\n".join(lines)

    def preview(self, descending=False):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[: self.PREVIEW_SIZE]]

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None

    def get_engine_employees(self):
        """Return copies of employee records in LotteryEngine format."""
        return [dict(e) for e in self.employees]
