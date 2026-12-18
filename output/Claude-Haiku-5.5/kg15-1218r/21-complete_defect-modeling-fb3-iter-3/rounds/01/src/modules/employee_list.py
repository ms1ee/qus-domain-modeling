"""Employee list import, statistics, preview and query."""

import re
from datetime import datetime

from utils.file_utils import FileUtils


_SPLIT_PATTERN = re.compile(r"[,\t;\uFF0C]")
_INT_PATTERN = re.compile(r"[+-]?\d+")


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported."""


class EmployeeListManager:
    """Manages the loaded employee list.

    Each employee is a dict with keys:
    "name", "employee_id", "score" (participation points), "tenure" (months).
    """

    def __init__(self, file_utils=None):
        self.employees = []
        self.source_file_path = None
        self.imported_at = None
        self._file_utils = file_utils or FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import employees from a CSV/text file and return the employee list.

        Raises EmployeeImportError with a Chinese message if the format is wrong.
        """
        lines = self._file_utils.read_text_lines(path)
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file_path = path
        self.imported_at = datetime.now()
        return employees

    def parse_lines(self, lines):
        """Parse text lines into employee dicts."""
        employees = []
        seen_ids = set()
        first_record_checked = False

        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue

            parts = [part.strip() for part in _SPLIT_PATTERN.split(line)]

            if not first_record_checked:
                first_record_checked = True
                if self._is_header_line(parts):
                    continue

            if len(parts) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：每行必须包含姓名、工号、参与积分、在职月数四个字段，"
                    "并以逗号分隔。"
                )

            name, employee_id, points_text, tenure_text = parts

            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少姓名字段。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行缺少工号字段。")
            if len(employee_id) < 2:
                raise EmployeeImportError(f"第{line_no}行工号格式错误：工号至少需要2位以确定部门。")
            if not points_text:
                raise EmployeeImportError(f"第{line_no}行缺少参与积分字段。")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行缺少在职月数字段。")

            if not _INT_PATTERN.fullmatch(points_text):
                raise EmployeeImportError(f"第{line_no}行参与积分必须为整数：'{points_text}'。")
            if not _INT_PATTERN.fullmatch(tenure_text):
                raise EmployeeImportError(f"第{line_no}行在职月数必须为整数：'{tenure_text}'。")

            points = int(points_text)
            tenure = int(tenure_text)
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行在职月数不能为负数。")

            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：'{employee_id}'。")
            seen_ids.add(employee_id)

            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": points,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _is_header_line(parts):
        """Detect an optional header row such as 'name,id,points,tenure'."""
        if len(parts) != 4:
            return False
        lowered = [part.lower() for part in parts]
        keywords = ("name", "姓名", "id", "工号", "points", "积分", "tenure", "months", "月")
        has_keyword = any(any(key in field for key in keywords) for field in lowered)
        return has_keyword and not _INT_PATTERN.fullmatch(parts[2])

    # ------------------------------------------------------------- statistics
    def build_summary(self, employees=None):
        """Return the summary statistics text for the given (or loaded) employees."""
        employees = self.employees if employees is None else employees
        if not employees:
            return "No employee data loaded."

        total = len(employees)
        department_counts = {}
        for employee in employees:
            code = employee["employee_id"][:2]
            department_counts[code] = department_counts.get(code, 0) + 1

        points = [employee["score"] for employee in employees]
        lines = [
            "=== Employee List Summary ===",
            f"Total employees: {total}",
            "Department headcount ratios (first 2 digits of employee ID):",
        ]
        for code in sorted(department_counts):
            count = department_counts[code]
            lines.append(f"  Department {code}: {count} ({count / total * 100:.2f}%)")
        lines.append(
            "Participation points - max: {}, min: {}, average: {:.2f}".format(
                max(points), min(points), sum(points) / total
            )
        )
        return "\n".join(lines)

    # ---------------------------------------------------------------- preview
    def preview_top10(self, descending=True, employees=None):
        """Return up to 10 employees sorted by length of employment."""
        employees = self.employees if employees is None else employees
        ordered = sorted(employees, key=lambda employee: employee["tenure"], reverse=descending)
        return ordered[:10]

    # ------------------------------------------------------------------ query
    def query_by_id(self, employee_id, employees=None):
        """Return the employee with the exact employee ID, or None."""
        employees = self.employees if employees is None else employees
        for employee in employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None
