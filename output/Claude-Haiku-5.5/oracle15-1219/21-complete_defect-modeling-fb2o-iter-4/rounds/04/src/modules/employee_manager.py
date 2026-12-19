"""Employee list import, statistics, preview and query."""
import csv
import os
from datetime import datetime

from utils.file_utils import FileUtils
from utils.text_utils import format_table

HEADER_KEYWORDS = ("name", "姓名", "id", "工号", "员工编号", "积分", "points", "月", "tenure")
FIELD_LABELS = ("姓名", "工号", "参与积分", "在职月数")


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported. The message is in Chinese."""


class EmployeeManager:
    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []
        self.source_file = ""
        self.imported_at = None

    # ----- import -----
    def import_file(self, path):
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            text = self.file_utils.read_text(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc
        employees = self.parse_text(text)
        self.employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(employees)

    def parse_text(self, text):
        employees = []
        seen_ids = set()
        header_checked = False
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_line(line, line_no)
            if not header_checked:
                header_checked = True
                if self._looks_like_header(fields):
                    continue
            employee = self._build_employee(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(f"第{line_no}行：工号 {employee['employee_id']} 重复。")
            seen_ids.add(employee["employee_id"])
            employees.append(employee)
        if not employees:
            raise EmployeeImportError("文件中没有有效的员工数据。")
        return employees

    @staticmethod
    def _split_line(line, line_no):
        try:
            if "," not in line and "\t" in line:
                fields = line.split("\t")
            else:
                fields = next(csv.reader([line], skipinitialspace=True))
        except csv.Error as exc:
            raise EmployeeImportError(f"第{line_no}行格式错误：{exc}") from exc
        if len(fields) == 1 and " " in line:
            fields = line.split()
        return [f.strip() for f in fields]

    @staticmethod
    def _looks_like_header(fields):
        if len(fields) < 3:
            return False
        try:
            int(fields[2])
            return False
        except ValueError:
            pass
        joined = " ".join(fields).lower()
        return any(keyword in joined for keyword in HEADER_KEYWORDS)

    def _build_employee(self, fields, line_no):
        if len(fields) < 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：应包含姓名、工号、参与积分、在职月数四个字段，"
                f"实际只有{len(fields)}个字段。"
            )
        values = fields[:4]
        for label, value in zip(FIELD_LABELS, values):
            if not value:
                raise EmployeeImportError(f"第{line_no}行缺少字段：{label}。")
        name, employee_id, points_text, tenure_text = values
        if len(employee_id) < 2 or not employee_id.isdigit():
            raise EmployeeImportError(f"第{line_no}行工号格式错误：工号必须为至少两位的数字。")
        points = self._parse_non_negative_int(points_text, "参与积分", line_no)
        tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)
        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_non_negative_int(text, label, line_no):
        try:
            value = int(text)
        except ValueError as exc:
            raise EmployeeImportError(f"第{line_no}行{label}格式错误：'{text}' 不是整数。") from exc
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行{label}格式错误：不能为负数。")
        return value

    # ----- statistics -----
    def department_stats(self):
        total = len(self.employees)
        counts = {}
        for employee in self.employees:
            code = employee["employee_id"][:2]
            counts[code] = counts.get(code, 0) + 1
        return {
            code: {"headcount": count, "ratio": (count / total) if total else 0.0}
            for code, count in sorted(counts.items())
        }

    def build_summary(self):
        if not self.employees:
            return "No employee list loaded."
        scores = [e["score"] for e in self.employees]
        lines = [
            "=== Employee List Summary ===",
            f"Source file: {self.source_file}",
            f"Imported at: {self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {len(self.employees)}",
            "",
            "Department headcount ratios (first 2 digits of employee ID):",
        ]
        for code, info in self.department_stats().items():
            lines.append(f"  Department {code}: {info['headcount']} ({info['ratio'] * 100:.2f}%)")
        lines += [
            "",
            "Participation points:",
            f"  Maximum: {max(scores)}",
            f"  Minimum: {min(scores)}",
            f"  Average: {sum(scores) / len(scores):.2f}",
        ]
        return "\n".join(lines)

    # ----- preview and query -----
    def preview_text(self, order="desc", limit=10):
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        if not self.employees:
            return "No employee list loaded."
        ranked = sorted(self.employees, key=lambda e: e["tenure"], reverse=(order == "desc"))[:limit]
        headers = ["Index", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]
        rows = [
            [i, e["name"], e["employee_id"], e["employee_id"][:2], e["score"], e["tenure"]]
            for i, e in enumerate(ranked, start=1)
        ]
        return format_table(headers, rows)

    def find_by_id(self, employee_id):
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
