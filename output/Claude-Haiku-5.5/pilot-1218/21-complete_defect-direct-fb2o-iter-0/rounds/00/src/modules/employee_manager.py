"""Employee list import, statistics, preview and query."""

import csv
import os
from collections import Counter

from utils.file_utils import FileUtils
from utils.console import print_table


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported."""


def get_department(employee_id):
    """Department code is derived from the first two digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Manages the imported employee list."""

    HEADER_ALIASES = {"name", "姓名"}
    FIELD_COUNT = 4

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path):
        """Import employees from a CSV/text file. Returns the number imported."""
        path = (path or "").strip().strip('"')
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在或无法访问：{path}")
        try:
            lines = self.file_utils.read_text_lines(path)
        except ValueError as exc:
            raise EmployeeImportError(str(exc)) from exc
        employees = self.parse_lines(lines)
        self.employees = employees
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw text lines into employee dicts; raises EmployeeImportError on error."""
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().replace("\uff0c", ",")
            if not line:
                continue

            fields = self._split_fields(line)

            if first_record:
                first_record = False
                if fields and fields[0].strip().lower() in self.HEADER_ALIASES:
                    continue  # header row

            if len(fields) != self.FIELD_COUNT:
                raise EmployeeImportError(
                    f"第 {line_no} 行格式错误：每行必须包含 姓名、工号、参与积分、在职月数 "
                    f"四个字段（当前为 {len(fields)} 个字段）。"
                )

            name, employee_id, score_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第 {line_no} 行缺少姓名字段。")
            if not employee_id:
                raise EmployeeImportError(f"第 {line_no} 行缺少工号字段。")
            if len(employee_id) < 2:
                raise EmployeeImportError(f"第 {line_no} 行工号长度不足，至少需要2位（用于识别部门）。")
            if not score_text:
                raise EmployeeImportError(f"第 {line_no} 行缺少参与积分字段。")
            if not tenure_text:
                raise EmployeeImportError(f"第 {line_no} 行缺少在职月数字段。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第 {line_no} 行工号 {employee_id} 重复。")

            score = self._parse_non_negative_int(score_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            row = next(csv.reader([line]))
            return [field.strip() for field in row]
        if "\t" in line:
            return [field.strip() for field in line.split("\t")]
        return line.split()

    @staticmethod
    def _parse_non_negative_int(text, label, line_no):
        try:
            value = int(text)
        except ValueError as exc:
            raise EmployeeImportError(f"第 {line_no} 行{label}必须为整数。") from exc
        if value < 0:
            raise EmployeeImportError(f"第 {line_no} 行{label}不能为负数。")
        return value

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def get_statistics(self):
        total = len(self.employees)
        if total == 0:
            return {"total": 0, "departments": {}, "score_max": 0, "score_min": 0, "score_avg": 0.0}
        counts = Counter(get_department(e["employee_id"]) for e in self.employees)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_statistics(self):
        stats = self.get_statistics()
        if stats["total"] == 0:
            print("No employee data loaded.")
            return
        print("\n=== Employee Statistics ===")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios:")
        rows = [
            [dept, info["count"], f"{info['ratio'] * 100:.2f}%"]
            for dept, info in stats["departments"].items()
        ]
        print_table(["Department", "Headcount", "Ratio"], rows)
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview(self, order="desc", limit=10):
        """Return the top `limit` records sorted by tenure (asc or desc)."""
        if not self.employees:
            return []
        reverse = order != "asc"
        return sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)[:limit]

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
