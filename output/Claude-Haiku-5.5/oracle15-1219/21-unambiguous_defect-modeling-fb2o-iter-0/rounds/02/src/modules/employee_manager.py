"""Employee list import, statistical summary, preview and query."""

import os
import re
from datetime import datetime

from utils.file_utils import FileUtils

HEADER_KEYWORDS = ("name", "姓名", "employee", "工号", "point", "积分", "tenure", "工龄", "month", "月")
FIELD_SEPARATOR = re.compile(r"[,\t;，]")
PREVIEW_SIZE = 10


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


class EmployeeManager:
    """Manages the imported employee list (dict records with name, employee_id, score, tenure)."""

    def __init__(self):
        self.employees = []
        self.source_file = None
        self.imported_at = None

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def department_code(employee_id):
        """Department is the first 2 digits of the employee ID."""
        return employee_id[:2]

    @staticmethod
    def _is_int(text):
        try:
            int(text)
            return True
        except (ValueError, TypeError):
            return False

    def _looks_like_header(self, fields):
        lowered = " ".join(fields).lower()
        has_keyword = any(keyword in lowered for keyword in HEADER_KEYWORDS)
        points_is_int = len(fields) >= 3 and self._is_int(fields[2])
        return has_keyword and not points_is_int

    def has_employees(self):
        return bool(self.employees)

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import a CSV/text employee file. Raises EmployeeImportError on any problem."""
        if not os.path.isfile(path):
            raise EmployeeImportError("文件不存在：{}".format(path))
        try:
            text = FileUtils().read_text(path)
        except OSError as exc:
            raise EmployeeImportError("无法读取文件：{}".format(exc)) from exc
        employees = self.parse_text(text)
        self.employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return employees

    def parse_text(self, text):
        """Parse text content of the form: name,employee_id,participation_points,tenure_months."""
        employees = []
        seen_ids = set()
        first_nonempty = True

        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            fields = [field.strip() for field in FIELD_SEPARATOR.split(line)]

            if first_nonempty:
                first_nonempty = False
                if self._looks_like_header(fields):
                    continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    "第{}行格式错误：必须包含姓名、工号、参与积分、工龄（月）共4个字段，"
                    "实际为{}个字段。".format(line_no, len(fields))
                )

            name, employee_id, points_text, tenure_text = fields
            if not name:
                raise EmployeeImportError("第{}行缺少姓名字段。".format(line_no))
            if not employee_id:
                raise EmployeeImportError("第{}行缺少工号字段。".format(line_no))
            if not points_text:
                raise EmployeeImportError("第{}行缺少参与积分字段。".format(line_no))
            if not tenure_text:
                raise EmployeeImportError("第{}行缺少工龄字段。".format(line_no))

            if not self._is_int(points_text):
                raise EmployeeImportError("第{}行参与积分必须为整数。".format(line_no))
            if not self._is_int(tenure_text):
                raise EmployeeImportError("第{}行工龄必须为整数（月）。".format(line_no))

            points = int(points_text)
            tenure = int(tenure_text)
            if points < 0:
                raise EmployeeImportError("第{}行参与积分不能为负数。".format(line_no))
            if tenure < 0:
                raise EmployeeImportError("第{}行工龄不能为负数。".format(line_no))
            if employee_id in seen_ids:
                raise EmployeeImportError("第{}行工号 {} 重复。".format(line_no, employee_id))

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    # ------------------------------------------------------------------ views
    def build_summary(self):
        if not self.employees:
            return "No employee list loaded."
        total = len(self.employees)
        counts = {}
        for employee in self.employees:
            code = self.department_code(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1

        scores = [employee["score"] for employee in self.employees]
        lines = [
            "=== Employee List Summary ===",
            "Source file: {}".format(self.source_file),
            "Imported at: {}".format(self.imported_at.strftime("%Y-%m-%d %H:%M:%S")),
            "Total number of people: {}".format(total),
            "Department headcount ratios (by first 2 digits of employee ID):",
        ]
        for code in sorted(counts):
            count = counts[code]
            lines.append("  Dept {}: {} people ({:.2f}%)".format(code, count, count / total * 100))
        lines.append("Participation points distribution:")
        lines.append("  Maximum: {}".format(max(scores)))
        lines.append("  Minimum: {}".format(min(scores)))
        lines.append("  Average: {:.2f}".format(sum(scores) / total))
        return "\n".join(lines)

    def build_preview(self, descending=True):
        if not self.employees:
            return "No employee list loaded."
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)[:PREVIEW_SIZE]
        order_text = "descending" if descending else "ascending"
        lines = [
            "=== Preview: top {} by length of employment ({}) ===".format(PREVIEW_SIZE, order_text),
            "{:<5}{:<16}{:<14}{:<10}{:<14}".format("No.", "Name", "Employee ID", "Points", "Tenure(mo)"),
        ]
        for index, employee in enumerate(ordered, start=1):
            lines.append("{:<5}{:<16}{:<14}{:<10}{:<14}".format(
                index, employee["name"], employee["employee_id"],
                employee["score"], employee["tenure"]))
        return "\n".join(lines)

    def query(self, employee_id):
        """Return the employee dict with the exact employee ID, or None."""
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
