"""Employee list import, summary, preview and query."""

import re
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported (message in Chinese)."""


HEADER_KEYWORDS = {
    "name", "姓名", "employee_id", "employee id", "employeeid", "id", "工号",
    "员工编号", "points", "participation points", "积分", "参与积分",
    "tenure", "length of employment", "工龄", "工龄(月)", "months",
}

SPLIT_PATTERN = re.compile(r"[,，\t;；]")


class EmployeeList:
    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.source_file_path = ""
        self.imported_at = None
        self.employees = []

    @property
    def total_count(self):
        return len(self.employees)

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path):
        """Parse a CSV/text file: name, employee ID, participation points, tenure (months)."""
        try:
            lines = self.file_utils.read_text_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError("导入失败：文件不存在，导入已终止。")
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件（{exc}），导入已终止。")

        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            cells = [c.strip() for c in SPLIT_PATTERN.split(line)]

            if first_record:
                first_record = False
                if any(c.lower() in HEADER_KEYWORDS for c in cells):
                    continue  # header row

            if len(cells) != 4 or any(c == "" for c in cells):
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：每行必须包含姓名、工号、参与积分、工龄（月）四个字段，"
                    "且字段不能缺失。导入已终止。"
                )

            name, emp_id, points_text, tenure_text = cells

            try:
                points = int(points_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行错误：参与积分必须为整数。导入已终止。")
            if points < 0:
                raise EmployeeImportError(f"第{line_no}行错误：参与积分不能为负数。导入已终止。")

            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行错误：工龄（月）必须为整数。导入已终止。")
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行错误：工龄不能为负数。导入已终止。")

            if len(emp_id) < 2 or not emp_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{line_no}行错误：工号格式不正确，工号前两位必须为数字部门代码。导入已终止。"
                )
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行错误：工号 {emp_id} 重复。导入已终止。")
            seen_ids.add(emp_id)

            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。")

        self.employees = employees
        self.source_file_path = path
        self.imported_at = datetime.now()

    # ------------------------------------------------------------------ #
    # Statistics and queries
    # ------------------------------------------------------------------ #
    @staticmethod
    def department_of(employee):
        return employee["employee_id"][:2]

    def department_stats(self):
        """Return sorted list of (department code, headcount, ratio in percent)."""
        counts = {}
        for emp in self.employees:
            code = self.department_of(emp)
            counts[code] = counts.get(code, 0) + 1
        total = len(self.employees)
        return [
            (code, counts[code], counts[code] / total * 100.0)
            for code in sorted(counts)
        ]

    def points_stats(self):
        """Return (max, min, average) of participation points, or None if empty."""
        if not self.employees:
            return None
        scores = [e["score"] for e in self.employees]
        return max(scores), min(scores), sum(scores) / len(scores)

    def preview(self, descending=True, limit=10):
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id):
        target = employee_id.strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    def format_summary(self):
        lines = [
            "=== Employee List Summary ===",
            f"Source file: {self.source_file_path}",
            f"Imported at: {self.imported_at:%Y-%m-%d %H:%M:%S}" if self.imported_at else "Imported at: -",
            f"Total employees: {self.total_count}",
            "Department headcount ratios:",
        ]
        for code, count, ratio in self.department_stats():
            lines.append(f"  Dept {code}: {count} ({ratio:.2f}%)")
        stats = self.points_stats()
        if stats:
            mx, mn, avg = stats
            lines.append(
                f"Participation points: max={mx}, min={mn}, average={avg:.2f}"
            )
        return "\n".join(lines)
