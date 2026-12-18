"""Employee list import, statistics, preview and query."""

import os
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported. The message is in Chinese."""


class EmployeeManager:
    """Manages the imported employee list.

    Each employee is a dict with keys: "name", "employee_id", "score" (participation
    points, int) and "tenure" (length of employment in months, int).
    """

    PREVIEW_SIZE = 10
    HEADER_KEYWORDS = (
        "name", "employee", "id", "point", "tenure", "month", "employment",
        "姓名", "工号", "积分", "工龄",
    )

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []
        self.source_file = None
        self.imported_at = None

    # ------------------------------------------------------------------ import
    def import_file(self, file_path):
        """Import an employee list from a CSV/TXT file. Returns the number of employees."""
        file_path = os.path.abspath(os.path.expanduser(file_path.strip().strip('"')))
        if not os.path.isfile(file_path):
            raise EmployeeImportError(f"文件不存在：{file_path}，导入已终止。")
        try:
            lines = self.file_utils.read_text_lines(file_path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}，导入已终止。")
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file = file_path
        self.imported_at = datetime.now()
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw text lines into employee dicts, validating every field."""
        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)
            is_first = first_record
            first_record = False
            if is_first and self._is_header(fields):
                continue
            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：应包含姓名、工号、参与积分、工龄（月）四个字段，"
                    f"实际为{len(fields)}个字段，导入已终止。"
                )
            if not all(fields):
                raise EmployeeImportError(
                    f"第{line_no}行缺少必填字段（姓名、工号、参与积分、工龄），导入已终止。"
                )
            name, employee_id, points_text, tenure_text = fields
            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"第{line_no}行工号格式不正确（至少需要2位字符以识别部门），导入已终止。"
                )
            points = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄（月）")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{employee_id}，导入已终止。")
            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })
        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _is_header(self, fields):
        text = " ".join(fields).lower()
        has_keyword = any(keyword in text for keyword in self.HEADER_KEYWORDS)
        third_is_int = len(fields) > 2 and self._is_int(fields[2])
        return has_keyword and not third_is_int

    @staticmethod
    def _is_int(text):
        try:
            int(text)
            return True
        except ValueError:
            return False

    @staticmethod
    def _parse_non_negative_int(text, line_no, label):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(
                f"第{line_no}行{label}必须为整数（当前值：'{text}'），导入已终止。"
            )
        if value < 0:
            raise EmployeeImportError(
                f"第{line_no}行{label}必须为非负整数（当前值：{value}），导入已终止。"
            )
        return value

    # -------------------------------------------------------------- statistics
    def get_total_count(self):
        return len(self.employees)

    @staticmethod
    def get_department_code(employee_id):
        """Department code is the first 2 characters of the employee ID."""
        return employee_id[:2]

    def get_department_statistics(self):
        """Return {code: {"headcount": int, "ratio": float}} sorted by code."""
        total = len(self.employees)
        counts = {}
        for employee in self.employees:
            code = self.get_department_code(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        return {
            code: {"headcount": count, "ratio": (count / total) if total else 0.0}
            for code, count in sorted(counts.items())
        }

    def get_points_statistics(self):
        """Return maximum, minimum and average participation points."""
        if not self.employees:
            return {"max": 0, "min": 0, "avg": 0.0}
        points = [e["score"] for e in self.employees]
        return {
            "max": max(points),
            "min": min(points),
            "avg": sum(points) / len(points),
        }

    def build_summary_text(self):
        if not self.employees:
            return "No employees loaded."
        imported = self.imported_at.strftime("%Y-%m-%d %H:%M:%S") if self.imported_at else "N/A"
        lines = [
            "--- Employee List Summary ---",
            f"Source file: {self.source_file}",
            f"Imported at: {imported}",
            f"Total employees: {self.get_total_count()}",
            "",
            "Department headcount ratios:",
        ]
        for code, info in self.get_department_statistics().items():
            lines.append(
                f"  Department {code}: {info['headcount']} ({info['ratio'] * 100:.2f}%)"
            )
        points = self.get_points_statistics()
        lines += [
            "",
            "Participation points distribution:",
            f"  Maximum: {points['max']}",
            f"  Minimum: {points['min']}",
            f"  Average: {points['avg']:.2f}",
        ]
        return "\n".join(lines)

    def print_summary(self):
        print(self.build_summary_text())

    # ------------------------------------------------------- preview and query
    def preview(self, ascending=True):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[: self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None

    @staticmethod
    def format_table(employees):
        if not employees:
            return "No employee records to display."
        header = f"{'Name':<12}{'Employee ID':<14}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}"
        lines = [header, "-" * len(header)]
        for e in employees:
            lines.append(
                f"{e['name']:<12}{e['employee_id']:<14}"
                f"{e['employee_id'][:2]:<6}{e['score']:>8}{e['tenure']:>11}"
            )
        return "\n".join(lines)
