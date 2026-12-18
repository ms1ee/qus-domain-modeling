"""Employee list import, statistics, preview and query."""

import csv
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee file is missing fields or contains invalid data."""


HEADER_NAMES = {"name", "姓名"}


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self.employees = []
        self.source_path = None

    # ------------------------------------------------------------------ #
    # Utilities
    # ------------------------------------------------------------------ #
    @staticmethod
    def get_department(employee_id):
        """Department is derived from the first two digits of the employee ID."""
        return str(employee_id)[:2]

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path):
        """Import an employee file. On failure nothing is replaced and an exception is raised."""
        try:
            text = self._file_utils.read_text(path)
        except UnicodeError:
            raise EmployeeImportError("导入失败：文件编码无法识别，请使用 UTF-8 或 GBK 编码。")
        employees = self.parse_text(text)
        self.employees = employees
        self.source_path = path
        return len(employees)

    def parse_text(self, text):
        """Parse CSV/text content into a list of employee dictionaries."""
        employees = []
        first_record = True
        for line_no, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip().replace("，", ",")
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)
            is_header = first_record and bool(fields) and fields[0].lower() in HEADER_NAMES
            first_record = False
            if is_header:
                continue
            employees.append(self._parse_record(fields, line_no))
        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            fields = next(csv.reader([line]))
        elif "\t" in line:
            fields = line.split("\t")
        else:
            fields = line.split()
        return [f.strip() for f in fields]

    @staticmethod
    def _parse_record(fields, line_no):
        if len(fields) < 4:
            raise EmployeeImportError(
                f"导入失败：第 {line_no} 行缺少字段（需要：姓名、工号、积分、司龄）。"
            )
        if len(fields) > 4:
            raise EmployeeImportError(
                f"导入失败：第 {line_no} 行字段数量过多（需要：姓名、工号、积分、司龄）。"
            )
        if any(not f for f in fields):
            raise EmployeeImportError(f"导入失败：第 {line_no} 行存在空字段。")

        name, employee_id, score_text, tenure_text = fields

        if len(employee_id) < 2 or not employee_id.isdigit():
            raise EmployeeImportError(
                f"导入失败：第 {line_no} 行工号格式错误（工号应为数字，且至少两位）。"
            )

        try:
            score = int(score_text)
        except ValueError:
            raise EmployeeImportError(f"导入失败：第 {line_no} 行积分必须为整数。")
        if score < 0:
            raise EmployeeImportError(f"导入失败：第 {line_no} 行积分不能为负数。")

        try:
            tenure = int(tenure_text)
        except ValueError:
            raise EmployeeImportError(f"导入失败：第 {line_no} 行司龄必须为整数（月）。")
        if tenure < 0:
            raise EmployeeImportError(f"导入失败：第 {line_no} 行司龄不能为负数。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def get_statistics(self):
        """Return summary statistics, or None if no employees are loaded."""
        if not self.employees:
            return None
        total = len(self.employees)
        counts = Counter(self.get_department(e["employee_id"]) for e in self.employees)
        departments = {d: (c, c / total) for d, c in sorted(counts.items())}
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self):
        stats = self.get_statistics()
        if stats is None:
            return "No employee data available."
        lines = [
            "",
            "===== Employee Statistics =====",
            f"Total employees: {stats['total']}",
            "Department headcount ratio:",
        ]
        for dept, (count, ratio) in stats["departments"].items():
            lines.append(f"  Dept {dept}: {count} ({ratio * 100:.2f}%)")
        lines.append(
            "Participation points: "
            f"max {stats['score_max']}, min {stats['score_min']}, average {stats['score_avg']:.2f}"
        )
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview(self, descending=False, limit=10):
        """Return up to `limit` employees sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id):
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    @staticmethod
    def format_table(rows):
        header = f"{'No.':<6}{'Name':<14}{'Employee ID':<14}{'Dept':<6}{'Points':<10}{'Tenure(m)':<10}"
        lines = [header, "-" * len(header)]
        for i, e in enumerate(rows, start=1):
            lines.append(
                f"{i:<6}{e['name']:<14}{e['employee_id']:<14}"
                f"{EmployeeManager.get_department(e['employee_id']):<6}"
                f"{e['score']:<10}{e['tenure']:<10}"
            )
        if not rows:
            lines.append("(no records)")
        return "\n".join(lines)
