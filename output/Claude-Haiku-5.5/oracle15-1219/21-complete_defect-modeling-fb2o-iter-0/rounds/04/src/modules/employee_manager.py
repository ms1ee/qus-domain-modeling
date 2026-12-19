"""Employee list import, statistics, preview and query."""

import os
import re
from datetime import datetime

from utils.file_utils import FileUtils

HEADER_NAMES = {"name", "姓名"}


class ListImportError(Exception):
    """Raised when the employee list cannot be imported (message is in Chinese)."""


def get_department_code(employee_id):
    """Department code is parsed from the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeManager:
    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []
        self.source_file_path = None
        self.imported_at = None

    # ----------------------------------------------------------------- import
    def import_file(self, path):
        """Import a CSV/TXT employee list. Returns the number of imported employees."""
        if not os.path.isfile(path):
            raise ListImportError(f"文件不存在: {path}")
        try:
            lines = self.file_utils.read_text_lines(path)
        except (OSError, ValueError) as exc:
            raise ListImportError(f"无法读取文件: {exc}") from exc

        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file_path = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(employees)

    def parse_lines(self, lines):
        employees = []
        seen_ids = set()
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue

            fields = self._split_fields(line)
            if line_no == 1 and fields and fields[0].lower() in HEADER_NAMES:
                continue  # optional header row

            if len(fields) != 4:
                raise ListImportError(
                    f"第{line_no}行格式错误：应包含姓名、工号、参与积分、司龄(月)共4个字段，"
                    f"实际为{len(fields)}个字段。"
                )

            name, employee_id, score_text, tenure_text = fields
            if not name:
                raise ListImportError(f"第{line_no}行缺少姓名字段。")
            if not employee_id:
                raise ListImportError(f"第{line_no}行缺少工号字段。")
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise ListImportError(
                    f"第{line_no}行工号格式错误：工号前两位必须为数字（用于识别部门）。"
                )

            score = self._parse_non_negative_int(score_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "司龄(月)")

            if employee_id in seen_ids:
                raise ListImportError(f"第{line_no}行工号 {employee_id} 重复。")
            seen_ids.add(employee_id)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise ListImportError("名单为空，没有可导入的员工记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line or "\t" in line or "，" in line:
            normalized = line.replace("，", ",").replace("\t", ",")
            return [part.strip() for part in normalized.split(",")]
        return line.split()

    @staticmethod
    def _parse_non_negative_int(text, line_no, label):
        if not text:
            raise ListImportError(f"第{line_no}行缺少{label}字段。")
        if not re.fullmatch(r"\+?\d+", text):
            raise ListImportError(f"第{line_no}行{label}必须为整数，实际为“{text}”。")
        return int(text)

    # ------------------------------------------------------------- statistics
    def get_statistics(self):
        total = len(self.employees)
        if total == 0:
            return {
                "total": 0,
                "departments": [],
                "points": {"max": 0, "min": 0, "average": 0.0},
            }

        dept_counts = {}
        for employee in self.employees:
            code = get_department_code(employee["employee_id"])
            dept_counts[code] = dept_counts.get(code, 0) + 1

        departments = [
            {"code": code, "headcount": count, "ratio": count / total}
            for code, count in sorted(dept_counts.items())
        ]

        scores = [employee["score"] for employee in self.employees]
        points = {
            "max": max(scores),
            "min": min(scores),
            "average": sum(scores) / total,
        }
        return {"total": total, "departments": departments, "points": points}

    # ---------------------------------------------------------- preview/query
    def top_by_tenure(self, descending=True, limit=10):
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id):
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
