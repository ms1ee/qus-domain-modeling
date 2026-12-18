"""Employee list import, statistics, preview and query."""

import csv
import re
from collections import Counter

from utils.file_utils import FileUtils
from utils.table_formatter import format_table

HEADER_KEYWORDS = ("name", "employee", "姓名", "工号", "员工")
INTEGER_PATTERN = re.compile(r"^\d+$")
PREVIEW_SIZE = 10


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported; the import is then terminated."""


def department_of(employee_id):
    """Department code = first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeManager:
    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []
        self._source_file = ""

    @property
    def employees(self):
        return list(self._employees)

    @property
    def source_file(self):
        return self._source_file

    def import_file(self, path):
        """Import a CSV/text employee list. On any error the previous state is kept."""
        lines = self._file_utils.read_lines(path)
        numbered = [(no, line) for no, line in enumerate(lines, start=1) if line.strip()]
        if not numbered:
            raise EmployeeImportError("导入失败：文件为空。")

        employees = []
        seen_ids = set()
        for position, (line_no, line) in enumerate(numbered):
            fields = self._split_line(line, line_no)
            if position == 0 and self._is_header(fields):
                continue
            employee = self._parse_fields(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行的员工编号 {employee['employee_id']} 重复。")
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。")

        self._employees = employees
        self._source_file = path
        return self.employees

    @staticmethod
    def _split_line(line, line_no):
        text = line.strip()
        try:
            if "," in text:
                fields = next(csv.reader([text]))
            elif "\t" in text:
                fields = text.split("\t")
            else:
                fields = text.split()
        except csv.Error as exc:
            raise EmployeeImportError(f"导入失败：第{line_no}行格式错误（{exc}）。")
        return [f.strip() for f in fields]

    @staticmethod
    def _is_header(fields):
        if len(fields) < 3 or INTEGER_PATTERN.match(fields[2]):
            return False
        joined = " ".join(fields).lower()
        return any(keyword in joined for keyword in HEADER_KEYWORDS)

    @staticmethod
    def _parse_fields(fields, line_no):
        if len(fields) != 4:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行格式错误，必须包含 姓名、员工编号、参与积分、工龄（月）四个字段"
                f"（实际为 {len(fields)} 个字段）。")
        if any(not f for f in fields):
            raise EmployeeImportError(f"导入失败：第{line_no}行存在缺失字段。")

        name, employee_id, points_text, tenure_text = fields
        if len(employee_id) < 2:
            raise EmployeeImportError(f"导入失败：第{line_no}行员工编号长度不足（至少需要2位，用于部门识别）。")
        if not INTEGER_PATTERN.match(points_text):
            raise EmployeeImportError(f"导入失败：第{line_no}行参与积分必须为非负整数。")
        if not INTEGER_PATTERN.match(tenure_text):
            raise EmployeeImportError(f"导入失败：第{line_no}行工龄（月）必须为非负整数。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": int(points_text),
            "tenure": int(tenure_text),
        }

    def _require_loaded(self):
        if not self._employees:
            raise RuntimeError("No employee list loaded.")

    def summary(self):
        """Return total headcount, points statistics and department ratios."""
        self._require_loaded()
        total = len(self._employees)
        scores = [e["score"] for e in self._employees]
        counts = Counter(department_of(e["employee_id"]) for e in self._employees)
        departments = {
            code: {"headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        }
        return {
            "total_people": total,
            "max_points": max(scores),
            "min_points": min(scores),
            "average_points": sum(scores) / total,
            "departments": departments,
        }

    def print_summary(self):
        info = self.summary()
        print("=== Employee List Statistics ===")
        print(f"Source file: {self._source_file}")
        print(f"Total people: {info['total_people']}")
        print(f"Participation points - max: {info['max_points']}, "
              f"min: {info['min_points']}, average: {info['average_points']:.2f}")
        print("Department headcount ratios:")
        rows = [[code, d["headcount"], f"{d['ratio']:.2%}"]
                for code, d in info["departments"].items()]
        print(format_table(["Department", "Headcount", "Ratio"], rows))

    def preview(self, order="desc"):
        """Top 10 records sorted by length of employment ('asc' or 'desc')."""
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        self._require_loaded()
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return [dict(e) for e in ordered[:PREVIEW_SIZE]]

    def find_by_id(self, employee_id):
        """Exact employee ID lookup; returns a copy of the record or None."""
        self._require_loaded()
        key = employee_id.strip()
        for employee in self._employees:
            if employee["employee_id"] == key:
                return dict(employee)
        return None
