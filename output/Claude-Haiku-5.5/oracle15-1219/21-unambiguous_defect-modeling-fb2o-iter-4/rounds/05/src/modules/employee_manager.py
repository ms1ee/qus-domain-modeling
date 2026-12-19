"""Employee list import, summary statistics, preview and query."""

import csv
import io
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils

HEADER_NAMES = {"name", "姓名"}


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self.employees = []
        self.source_file = None
        self.imported_at = None
        self._index = {}

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import a CSV/text employee file. Raises EmployeeImportError on failure."""
        if not self._file_utils.file_exists(path):
            raise EmployeeImportError(f"文件不存在: {path}")
        try:
            content = self._file_utils.read_text(path)
        except UnicodeDecodeError:
            raise EmployeeImportError("文件编码错误，请使用UTF-8编码保存文件")
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件: {exc}")

        employees = self.parse_content(content)
        self.employees = employees
        self._index = {e["employee_id"]: e for e in employees}
        self.source_file = path
        self.imported_at = datetime.now()
        return employees

    def parse_content(self, content):
        """Parse raw text content into employee dictionaries."""
        lines = [(no, line) for no, line in enumerate(content.splitlines(), start=1) if line.strip()]
        if not lines:
            raise EmployeeImportError("文件为空，未导入任何员工记录")

        delimiter = self._detect_delimiter(lines[0][1])
        employees = []
        seen_ids = set()
        first_row = True

        for line_no, line in lines:
            row = [field.strip() for field in next(csv.reader(io.StringIO(line), delimiter=delimiter))]
            if first_row:
                first_row = False
                if row and row[0].lower() in HEADER_NAMES:
                    continue

            if len(row) < 4 or any(not field for field in row[:4]):
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：缺少必要字段（姓名、工号、参与积分、工龄月数）"
                )

            name, employee_id, points_text, tenure_text = row[:4]
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号前两位必须为数字（用于识别部门）"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复: {employee_id}")
            seen_ids.add(employee_id)

            points = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄月数")

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
                "department": employee_id[:2],
            })

        if not employees:
            raise EmployeeImportError("未找到有效的员工记录")
        return employees

    @staticmethod
    def _detect_delimiter(first_line):
        if "\t" in first_line:
            return "\t"
        if ";" in first_line and "," not in first_line:
            return ";"
        return ","

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_name):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行{field_name}必须为整数")
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行{field_name}不能为负数")
        return value

    # ----------------------------------------------------------- statistics
    def build_summary(self):
        """Return summary statistics for the imported list."""
        if not self.employees:
            raise EmployeeImportError("尚未导入员工名单")
        total = len(self.employees)
        counts = Counter(e["department"] for e in self.employees)
        department_counts = dict(sorted(counts.items()))
        department_ratios = {dept: count / total for dept, count in department_counts.items()}
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "department_counts": department_counts,
            "department_ratios": department_ratios,
            "max_points": max(scores),
            "min_points": min(scores),
            "average_points": sum(scores) / total,
        }

    # ------------------------------------------------------ preview / query
    def preview(self, descending=False, limit=10):
        """Top records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def query(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        return self._index.get(employee_id.strip())
