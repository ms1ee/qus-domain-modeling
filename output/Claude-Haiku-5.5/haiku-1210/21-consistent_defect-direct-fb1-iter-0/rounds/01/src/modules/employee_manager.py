"""Employee list import, statistics, preview and query."""

import csv
import re

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported. The import is terminated."""


class EmployeeManager:
    """Manages the employee list imported from CSV/text files."""

    PREVIEW_SIZE = 10
    HEADER_NAMES = ("name", "姓名")
    INTEGER_PATTERN = re.compile(r"[+-]?\d+", re.ASCII)

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []

    @property
    def employees(self):
        return list(self._employees)

    def has_employees(self):
        return bool(self._employees)

    def import_file(self, path):
        """Import the employee list from a CSV or text file. Returns the imported employees."""
        text = self._file_utils.read_text(path)
        self._employees = self.parse_text(text)
        return self.employees

    def parse_text(self, text):
        """Parse employee records. Each line: name, employee ID, points, tenure (months)."""
        employees = []
        seen_ids = set()
        header_checked = False
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if not header_checked:
                header_checked = True
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue
            employee = self._parse_fields(line_no, fields)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(self._error(line_no, f"工号 {employee['employee_id']} 重复"))
            seen_ids.add(employee["employee_id"])
            employees.append(employee)
        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录，导入已终止。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            fields = next(csv.reader([line]))
        elif "\t" in line:
            fields = line.split("\t")
        else:
            fields = line.split()
        return [field.strip() for field in fields]

    def _parse_fields(self, line_no, fields):
        if len(fields) < 4:
            raise EmployeeImportError(self._error(
                line_no,
                f"字段缺失（需要4个字段：姓名、工号、参与积分、工龄，实际为{len(fields)}个）",
            ))
        if len(fields) > 4:
            raise EmployeeImportError(self._error(
                line_no, f"字段数量过多（需要4个字段，实际为{len(fields)}个）"
            ))
        name, employee_id, score_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(self._error(line_no, "姓名不能为空"))
        if not employee_id:
            raise EmployeeImportError(self._error(line_no, "工号不能为空"))
        if len(employee_id) < 2:
            raise EmployeeImportError(self._error(line_no, "工号长度不足，至少需要2位用于部门识别"))
        score = self._parse_non_negative_int(line_no, score_text, "参与积分")
        tenure = self._parse_non_negative_int(line_no, tenure_text, "工龄（月）")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    def _parse_non_negative_int(self, line_no, text, field_name):
        if text == "":
            raise EmployeeImportError(self._error(line_no, f"{field_name}字段缺失"))
        if not self.INTEGER_PATTERN.fullmatch(text):
            raise EmployeeImportError(self._error(line_no, f"{field_name}必须为整数，当前值为“{text}”"))
        value = int(text)
        if value < 0:
            raise EmployeeImportError(self._error(line_no, f"{field_name}不能为负数"))
        return value

    @staticmethod
    def _error(line_no, message):
        return f"导入失败：第 {line_no} 行{message}，导入已终止。"

    @staticmethod
    def department_of(employee_id):
        """Department code is the first 2 digits of the employee ID."""
        return employee_id[:2]

    def get_statistics(self):
        """Return summary statistics for the imported list."""
        total = len(self._employees)
        if total == 0:
            return {"total": 0, "departments": {}, "points": None}
        counts = {}
        for employee in self._employees:
            dept = self.department_of(employee["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self._employees]
        points = {
            "max": max(scores),
            "min": min(scores),
            "avg": sum(scores) / total,
        }
        return {"total": total, "departments": departments, "points": points}

    def format_summary(self):
        """Return the summary statistics as display lines."""
        stats = self.get_statistics()
        if stats["total"] == 0:
            return ["No employee data imported."]
        lines = [
            "=== Employee List Summary ===",
            f"Total employees: {stats['total']}",
            "Department headcount ratios (by first 2 digits of employee ID):",
        ]
        for dept, info in stats["departments"].items():
            lines.append(f"  {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        points = stats["points"]
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {points['max']}")
        lines.append(f"  Minimum: {points['min']}")
        lines.append(f"  Average: {points['avg']:.2f}")
        return lines

    def preview(self, ascending=True):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[: self.PREVIEW_SIZE]

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = employee_id.strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
