"""Employee list import, statistics, preview and query."""

from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import mean


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


def department_code(employee):
    """Department code is the first 2 digits of the employee ID."""
    return str(employee["employee_id"])[:2]


class EmployeeManager:
    """Manages the imported employee list."""

    HEADER_FIRST_FIELDS = ("name", "姓名", "员工姓名")

    def __init__(self):
        self.file_utils = FileUtils()
        self.employees = []
        self.source_file = None
        self.imported_at = None

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import a CSV/TXT employee list. Terminates with EmployeeImportError on failure."""
        if not self.file_utils.exists(path):
            raise EmployeeImportError("导入失败：文件不存在，请检查文件路径。")
        try:
            lines = self.file_utils.read_lines(path)
        except UnicodeDecodeError:
            raise EmployeeImportError("导入失败：文件编码无法识别，请使用 UTF-8 或 GBK 编码。")
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return employees

    def parse_lines(self, lines):
        """Parse raw lines into employee dictionaries."""
        employees = []
        seen_ids = set()
        first_row = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.replace("\ufeff", "").replace("，", ",").strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_row:
                first_row = False
                if self._is_header(fields):
                    continue
            if len(fields) < 4 or any(not f for f in fields[:4]):
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段缺失，每行应包含姓名、工号、参与积分、在职月数四个字段。"
                )
            if len(fields) > 4 and any(fields[4:]):
                raise EmployeeImportError(f"第{line_no}行格式错误：字段数量过多，应只包含四个字段。")
            name, employee_id, score_text, tenure_text = fields[:4]
            score = self._parse_non_negative_int(score_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行格式错误：工号“{employee_id}”重复。")
            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })
        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。")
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
        if not fields:
            return False
        if fields[0] not in self.HEADER_FIRST_FIELDS:
            return False
        if len(fields) < 3:
            return True
        try:
            int(fields[2])
            return False
        except ValueError:
            return True

    @staticmethod
    def _parse_non_negative_int(text, label, line_no):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：“{label}”必须为整数，当前值为“{text}”。"
            )
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行格式错误：“{label}”不能为负数。")
        return value

    # -------------------------------------------------------------- statistics
    def build_summary(self):
        """Return summary statistics as a dictionary."""
        total = len(self.employees)
        counts = Counter(department_code(e) for e in self.employees)
        scores = [e["score"] for e in self.employees]
        departments = []
        for code in sorted(counts):
            departments.append((code, counts[code], counts[code] / total if total else 0.0))
        return {
            "total": total,
            "departments": departments,
            "max_points": max(scores) if scores else 0,
            "min_points": min(scores) if scores else 0,
            "avg_points": mean(scores),
        }

    def format_summary(self):
        """Return summary statistics as printable lines."""
        summary = self.build_summary()
        lines = [
            "=== Employee List Summary ===",
            f"Source file: {self.source_file}",
            f"Total employees: {summary['total']}",
            "Department headcount ratios (dept = first 2 digits of employee ID):",
        ]
        for code, count, ratio in summary["departments"]:
            lines.append(f"  Dept {code}: {count} ({ratio * 100:.2f}%)")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {summary['max_points']}")
        lines.append(f"  Minimum: {summary['min_points']}")
        lines.append(f"  Average: {summary['avg_points']:.2f}")
        return lines

    # ----------------------------------------------------------- preview/query
    def preview(self, order="desc", limit=10):
        """Return top records sorted by length of employment."""
        if order not in ("asc", "desc"):
            raise ValueError("Sort order must be 'asc' or 'desc'.")
        ranked = sorted(self.employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ranked[:limit]

    def query(self, employee_id):
        """Return the employee with the given ID, or None if not found."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None

    @staticmethod
    def format_records(records):
        """Return a printable table of employee records."""
        lines = [f"{'No.':>4}  {'Name':<12} {'Employee ID':<12} {'Points':>7} {'Tenure(m)':>10}"]
        for index, emp in enumerate(records, start=1):
            lines.append(
                f"{index:>4}  {emp['name']:<12} {emp['employee_id']:<12} "
                f"{emp['score']:>7} {emp['tenure']:>10}"
            )
        return lines
