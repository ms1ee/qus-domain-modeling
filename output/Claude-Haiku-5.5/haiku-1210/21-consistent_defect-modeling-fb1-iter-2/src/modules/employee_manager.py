"""Employee list management: import, statistics, preview and query."""

import datetime
import re

from utils.file_utils import FileUtils


class LotteryImportError(Exception):
    """Raised when the employee list cannot be imported. Message is in Chinese."""


HEADER_KEYWORDS = ("name", "id", "point", "tenure", "month", "employ",
                   "姓名", "编号", "积分", "工龄", "月")
INTEGER_PATTERN = re.compile(r"[+-]?\d+")


class EmployeeManager:
    """Manages the imported employee list.

    Employees are stored as dictionaries with the keys:
    "name", "employee_id", "score" (participation points), "tenure" (months).
    """

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []
        self.source_file_path = None
        self.imported_at = None

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    @property
    def employees(self):
        """Return the list of loaded employees (dictionaries)."""
        return list(self._employees)

    def is_loaded(self):
        """Return True when an employee list has been imported."""
        return bool(self._employees)

    def import_file(self, path):
        """Import employees from a CSV or text file.

        Each record must contain: name, employee ID, participation points
        (integer) and length of employment in months (integer). Any missing
        or malformed field terminates the import with a Chinese error message.
        Returns the number of imported employees.
        """
        if not path or not self._file_utils.file_exists(path):
            raise LotteryImportError(f"导入失败：文件不存在或路径无效：{path}")
        try:
            lines = self._file_utils.read_text_lines(path)
        except (OSError, ValueError) as exc:
            raise LotteryImportError(f"导入失败：无法读取文件（{exc}）。")

        employees = []
        seen_ids = set()
        first_record = True
        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_record:
                first_record = False
                if self._looks_like_header(fields):
                    continue
            employee = self._parse_record(fields, lineno)
            if employee["employee_id"] in seen_ids:
                raise LotteryImportError(
                    f"导入失败：第{lineno}行员工编号重复：{employee['employee_id']}。"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise LotteryImportError("导入失败：文件中没有有效的员工记录。")

        self._employees = employees
        self.source_file_path = path
        self.imported_at = datetime.datetime.now()
        return len(employees)

    @staticmethod
    def _split_fields(line):
        """Split a record line by tab, comma (ASCII or full-width) or whitespace."""
        line = line.replace("，", ",")
        if "\t" in line:
            parts = line.split("\t")
        elif "," in line:
            parts = line.split(",")
        else:
            parts = line.split()
        fields = [part.strip() for part in parts]
        while len(fields) > 4 and fields[-1] == "":
            fields.pop()
        return fields

    @staticmethod
    def _looks_like_header(fields):
        """Return True when the first line is a column header row."""
        if len(fields) < 3:
            return False
        joined = " ".join(fields).lower()
        if not any(keyword in joined for keyword in HEADER_KEYWORDS):
            return False
        return not INTEGER_PATTERN.fullmatch(fields[2] or "")

    def _parse_record(self, fields, lineno):
        """Validate one record and convert it into an employee dictionary."""
        if len(fields) < 4:
            raise LotteryImportError(
                f"导入失败：第{lineno}行字段缺失（需要姓名、员工编号、参与积分、在职月数四个字段）。"
            )
        if len(fields) > 4:
            raise LotteryImportError(
                f"导入失败：第{lineno}行字段数量错误（应为四个字段）。"
            )
        name, employee_id, points_text, tenure_text = fields
        if not name:
            raise LotteryImportError(f"导入失败：第{lineno}行缺少姓名字段。")
        if not employee_id:
            raise LotteryImportError(f"导入失败：第{lineno}行缺少员工编号字段。")
        if not points_text:
            raise LotteryImportError(f"导入失败：第{lineno}行缺少参与积分字段。")
        if not tenure_text:
            raise LotteryImportError(f"导入失败：第{lineno}行缺少在职月数字段。")
        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise LotteryImportError(
                f"导入失败：第{lineno}行员工编号格式不正确（前两位应为数字部门代码）。"
            )
        points = self._parse_non_negative_int(points_text, lineno, "参与积分")
        tenure = self._parse_non_negative_int(tenure_text, lineno, "在职月数")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_non_negative_int(text, lineno, label):
        if not INTEGER_PATTERN.fullmatch(text):
            raise LotteryImportError(f"导入失败：第{lineno}行{label}必须为整数。")
        value = int(text)
        if value < 0:
            raise LotteryImportError(f"导入失败：第{lineno}行{label}不能为负数。")
        return value

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    @staticmethod
    def get_department_code(employee):
        """Department code is the first 2 digits of the employee ID."""
        return employee["employee_id"][:2]

    def get_summary(self):
        """Return summary statistics of the loaded list as a dictionary."""
        total = len(self._employees)
        counts = {}
        for emp in self._employees:
            code = self.get_department_code(emp)
            counts[code] = counts.get(code, 0) + 1
        departments = [
            {"code": code, "headcount": counts[code],
             "ratio": counts[code] / total if total else 0.0}
            for code in sorted(counts)
        ]
        points = [emp["score"] for emp in self._employees]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(points) if points else 0,
            "min_points": min(points) if points else 0,
            "average_points": (sum(points) / total) if total else 0.0,
        }

    def format_summary(self):
        """Return a human-readable summary text."""
        if not self._employees:
            return "No employee list loaded."
        summary = self.get_summary()
        lines = [
            "=== Employee List Summary ===",
            f"Source file: {self.source_file_path}",
            f"Imported at: {self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"Total people: {summary['total']}",
            "Department headcount ratios (dept = first 2 digits of employee ID):",
        ]
        for dept in summary["departments"]:
            lines.append(
                f"  Dept {dept['code']}: {dept['headcount']} people "
                f"({dept['ratio'] * 100:.2f}%)"
            )
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {summary['max_points']}")
        lines.append(f"  Minimum: {summary['min_points']}")
        lines.append(f"  Average: {summary['average_points']:.2f}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview(self, descending=False):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = (employee_id or "").strip()
        for emp in self._employees:
            if emp["employee_id"] == target:
                return emp
        return None
