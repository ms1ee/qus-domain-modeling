"""Employee list import, statistics, preview and query.

Employee records are dictionaries with the keys:
    "name", "employee_id", "score" (participation points), "tenure" (months of employment).
"""

import datetime
import csv
import os

from utils.file_utils import FileUtils
from utils.stats import department_code, department_headcounts


HEADER_KEYWORDS = {
    "name", "employee id", "employee_id", "employeeid", "id", "points", "score",
    "tenure", "months", "姓名", "工号", "员工编号", "编号", "积分", "参与积分", "工龄", "入职月数",
}


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported (message is in Chinese)."""


def _split_fields(line):
    """Split one line into fields supporting comma, tab, or whitespace separators."""
    if "," in line:
        return [field.strip() for field in next(csv.reader([line]))]
    if "\t" in line:
        return [field.strip() for field in line.split("\t")]
    return line.split()


def parse_employee_text(text):
    """Parse employee text content into a list of employee dictionaries.

    Expected fields per line: name, employee ID, participation points (integer),
    length of employment in months (integer). An optional header line is skipped.
    Raises EmployeeImportError with a Chinese message on any problem.
    """
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        raise EmployeeImportError("文件内容为空，导入已终止。")

    employees = []
    seen_ids = set()
    for line_no, line in enumerate(lines, start=1):
        fields = _split_fields(line)
        if line_no == 1 and any(field.lower() in HEADER_KEYWORDS for field in fields):
            continue

        if len(fields) != 4:
            raise EmployeeImportError(
                f"第{line_no}行格式不正确：每行必须包含姓名、员工编号、参与积分、工龄四个字段，导入已终止。"
            )
        name, employee_id, points_text, tenure_text = fields
        if not name or not employee_id or not points_text or not tenure_text:
            raise EmployeeImportError(f"第{line_no}行缺少必要字段，导入已终止。")
        if len(employee_id) < 2:
            raise EmployeeImportError(f"第{line_no}行员工编号格式不正确（至少需要2位），导入已终止。")

        try:
            points = int(points_text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行参与积分必须为整数，导入已终止。")
        try:
            tenure = int(tenure_text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行工龄（月数）必须为整数，导入已终止。")

        if points < 0:
            raise EmployeeImportError(f"第{line_no}行参与积分不能为负数，导入已终止。")
        if tenure < 0:
            raise EmployeeImportError(f"第{line_no}行工龄（月数）不能为负数，导入已终止。")
        if employee_id in seen_ids:
            raise EmployeeImportError(f"第{line_no}行员工编号 {employee_id} 重复，导入已终止。")
        seen_ids.add(employee_id)

        employees.append({
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        })

    if not employees:
        raise EmployeeImportError("文件中没有有效的员工数据，导入已终止。")
    return employees


class EmployeeList:
    """Holds an imported employee list and provides statistics and queries."""

    def __init__(self):
        self.employees = []
        self.source_file_name = ""
        self.imported_at = None
        self._file_utils = FileUtils()

    def import_file(self, path):
        """Import employees from a CSV/text file. Returns the number of imported employees."""
        try:
            text = self._file_utils.read_text(path)
        except (OSError, ValueError):
            raise EmployeeImportError(f"无法读取文件：{path}，导入已终止。")
        employees = parse_employee_text(text)
        self.employees = employees
        self.source_file_name = os.path.basename(path)
        self.imported_at = datetime.datetime.now()
        return len(employees)

    def total_count(self):
        return len(self.employees)

    def points_statistics(self):
        """Return maximum, minimum and average participation points."""
        if not self.employees:
            return {"max": 0, "min": 0, "avg": 0.0}
        scores = [employee["score"] for employee in self.employees]
        return {
            "max": max(scores),
            "min": min(scores),
            "avg": round(sum(scores) / len(scores), 2),
        }

    def department_ratios(self):
        """Return a sorted list of (department code, headcount, ratio in percent)."""
        counts = department_headcounts(self.employees)
        total = len(self.employees)
        result = []
        for code, headcount in counts.items():
            ratio = headcount * 100.0 / total if total else 0.0
            result.append((code, headcount, ratio))
        return result

    def summary(self):
        stats = self.points_statistics()
        return {
            "total": self.total_count(),
            "departments": self.department_ratios(),
            "max_points": stats["max"],
            "min_points": stats["min"],
            "avg_points": stats["avg"],
        }

    def preview(self, descending=True, limit=10):
        """Return up to `limit` records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
