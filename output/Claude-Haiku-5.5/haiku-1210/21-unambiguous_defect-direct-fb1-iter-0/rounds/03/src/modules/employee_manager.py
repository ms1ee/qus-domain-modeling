"""Employee list import, statistics, preview and query."""

import re

from utils.console import format_employee_table
from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee file cannot be imported. Message is in Chinese."""


FIELD_SPLIT_PATTERN = re.compile(r"[,\uff0c\t]")
HEADER_KEYWORDS = ("name", "employee", "姓名", "工号", "员工编号")
PREVIEW_LIMIT = 10


class EmployeeManager:
    """Manages the employee list."""

    def __init__(self, file_utils: FileUtils = None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []

    # ------------------------------------------------------------------ import
    def load_from_file(self, path: str) -> list:
        """Import employees from a CSV/text file.

        Expected fields per line: name, employee ID, participation points (integer),
        length of employment in months (integer). Any error terminates the import
        by raising EmployeeImportError with a Chinese message.
        """
        try:
            lines = self.file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}，导入已终止。")
        except ValueError:
            raise EmployeeImportError("文件编码无法识别（请使用UTF-8或GBK编码），导入已终止。")
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}，导入已终止。")

        employees = []
        seen_ids = set()
        checked_header = False
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = [field.strip() for field in FIELD_SPLIT_PATTERN.split(line)]
            if not checked_header:
                checked_header = True
                if self._is_header(fields):
                    continue
            employee = self._parse_fields(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行：员工编号 {employee['employee_id']} 重复，导入已终止。")
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")
        self.employees = employees
        return list(employees)

    @staticmethod
    def _is_header(fields: list) -> bool:
        joined = " ".join(fields).lower()
        return any(keyword in joined for keyword in HEADER_KEYWORDS)

    @staticmethod
    def _parse_int(value: str):
        if not value or not re.fullmatch(r"\d+", value):
            return None
        return int(value)

    def _parse_fields(self, fields: list, line_no: int) -> dict:
        if len(fields) < 4:
            raise EmployeeImportError(
                f"第{line_no}行：字段缺失（需要：姓名,员工编号,参与积分,入职月数），导入已终止。")
        if len(fields) > 4:
            raise EmployeeImportError(
                f"第{line_no}行：字段过多，格式不正确（需要：姓名,员工编号,参与积分,入职月数），导入已终止。")
        name, employee_id, score_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"第{line_no}行：姓名为空，导入已终止。")
        if not (employee_id.isdigit() and len(employee_id) >= 2):
            raise EmployeeImportError(
                f"第{line_no}行：员工编号格式不正确（应为至少两位数字），导入已终止。")
        score = self._parse_int(score_text)
        if score is None:
            raise EmployeeImportError(
                f"第{line_no}行：参与积分必须为非负整数，导入已终止。")
        tenure = self._parse_int(tenure_text)
        if tenure is None:
            raise EmployeeImportError(
                f"第{line_no}行：入职月数必须为非负整数，导入已终止。")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    # ----------------------------------------------------------------- access
    def get_employees(self) -> list:
        return list(self.employees)

    def has_employees(self) -> bool:
        return bool(self.employees)

    # -------------------------------------------------------------- statistics
    def get_summary(self) -> dict:
        """Return total count, department ratios and points statistics."""
        total = len(self.employees)
        counts = {}
        for emp in self.employees:
            dept = emp["employee_id"][:2]
            counts[dept] = counts.get(dept, 0) + 1
        departments = {
            dept: {"count": count, "ratio": (count / total) if total else 0.0}
            for dept, count in sorted(counts.items())
        }
        scores = [emp["score"] for emp in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / len(scores)) if scores else 0.0,
        }

    def print_summary(self) -> None:
        summary = self.get_summary()
        print("=== Employee Summary ===")
        print(f"Total employees: {summary['total']}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept, info in summary["departments"].items():
            print(f"  Dept {dept}: {info['count']} ({info['ratio']:.2%})")
        print(f"Participation points - max: {summary['score_max']}, "
              f"min: {summary['score_min']}, average: {summary['score_avg']:.2f}")

    # ----------------------------------------------------------- preview/query
    def preview(self, ascending: bool = True, limit: int = PREVIEW_LIMIT) -> list:
        """Top `limit` records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[:limit]

    def print_preview(self, ascending: bool = True) -> None:
        records = self.preview(ascending=ascending)
        order = "ascending" if ascending else "descending"
        print(f"=== Preview: top {len(records)} by tenure ({order}) ===")
        for line in format_employee_table(records):
            print(line)

    def find_by_id(self, employee_id: str):
        """Exact match on employee ID. Returns the employee dict or None."""
        employee_id = employee_id.strip()
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return dict(emp)
        return None
