"""Employee list import, summary statistics, preview and query."""

from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils

HEADER_KEYWORDS = {"name", "姓名"}
MAX_PREVIEW_ROWS = 10


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


def department_code(employee_id):
    """Department code is parsed from the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeListManager:
    """Manages the imported employee list."""

    def __init__(self):
        self.employees = []
        self.source_file_path = None
        self.imported_at = None
        self._file_utils = FileUtils()

    def is_loaded(self):
        return bool(self.employees)

    def import_file(self, path):
        """Import a CSV/TXT employee file.

        Each record: name, employee ID, participation points (integer),
        length of employment in months (integer). An optional header line
        starting with 'name' / '姓名' is skipped.
        Raises EmployeeImportError (with a Chinese message) on any format problem.
        """
        lines = self._file_utils.read_lines(path)
        employees = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip().replace("，", ",")
            if not line:
                continue
            fields = self._split_fields(line)
            if first_data_line:
                first_data_line = False
                if fields and fields[0].lower() in HEADER_KEYWORDS:
                    continue
            employee = self._parse_record(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行的员工编号 {employee['employee_id']} 重复。"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")

        self.employees = employees
        self.source_file_path = path
        self.imported_at = datetime.now()
        return employees

    def _split_fields(self, line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _parse_record(self, fields, line_no):
        if len(fields) < 4 or any(not field for field in fields[:4]):
            raise EmployeeImportError(
                f"第{line_no}行格式错误或字段缺失：需要包含姓名、员工编号、"
                "参与积分（整数）、在职月数（整数），导入已终止。"
            )
        name, employee_id, points_text, tenure_text = fields[:4]
        if len(employee_id) < 2:
            raise EmployeeImportError(
                f"第{line_no}行员工编号无效：至少需要2位字符以解析部门代码，导入已终止。"
            )
        points = self._parse_non_negative_int(points_text, "参与积分", line_no)
        tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)
        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    def _parse_non_negative_int(self, text, label, line_no):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(
                f"第{line_no}行的{label}必须为整数，当前值为 '{text}'，导入已终止。"
            )
        if value < 0:
            raise EmployeeImportError(
                f"第{line_no}行的{label}必须为非负整数，当前值为 '{text}'，导入已终止。"
            )
        return value

    def compute_summary(self):
        """Return summary statistics for the loaded list (or None if empty)."""
        if not self.employees:
            return None
        total = len(self.employees)
        scores = [employee["score"] for employee in self.employees]
        counts = Counter(department_code(e["employee_id"]) for e in self.employees)
        departments = [
            {
                "code": code,
                "headcount": counts[code],
                "ratio": counts[code] / total,
            }
            for code in sorted(counts)
        ]
        return {
            "total_people": total,
            "max_points": max(scores),
            "min_points": min(scores),
            "average_points": sum(scores) / total,
            "departments": departments,
        }

    def preview(self, descending=False):
        """Return up to 10 records sorted by length of employment."""
        ranked = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ranked[:MAX_PREVIEW_ROWS]

    def query_by_id(self, employee_id):
        """Return the employee with the exact ID, or None."""
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
