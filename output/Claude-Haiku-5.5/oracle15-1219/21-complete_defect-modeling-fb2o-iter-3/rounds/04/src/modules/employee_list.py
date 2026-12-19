"""Employee list import, summary statistics, preview and query."""

import re
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils

HEADER_NAMES = {"name", "姓名"}


class EmployeeImportError(Exception):
    """Raised when the employee file is missing or malformed.

    The message is written in Chinese and is shown to the user directly.
    """


def department_of(employee_id: str) -> str:
    """Return the department code, i.e. the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeListManager:
    """Imports and manages the employee list."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self._file_utils = FileUtils()
        self.employees = []
        self.source_file_path = None
        self.imported_at = None

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> list:
        """Import a CSV/text employee file.

        Each record must contain: name, employee ID, participation points
        (integer) and length of employment in months (integer). On any error
        an ``EmployeeImportError`` with a Chinese message is raised and the
        current list is left unchanged.
        """
        if not self._file_utils.file_exists(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            text = self._file_utils.read_text(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc

        employees = self.parse_text(text)
        self.employees = employees
        self.source_file_path = path
        self.imported_at = datetime.now()
        return employees

    def parse_text(self, text: str) -> list:
        """Parse the textual content of an employee file into employee dicts."""
        employees = []
        first_record = True
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)
            if first_record:
                first_record = False
                if fields and fields[0].lower() in HEADER_NAMES:
                    continue  # optional header row
            employees.append(self._parse_record(fields, line_no))

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(line: str) -> list:
        if "," in line:
            parts = line.split(",")
        elif "，" in line:
            parts = line.split("，")
        elif "\t" in line:
            parts = line.split("\t")
        elif ";" in line:
            parts = line.split(";")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _parse_record(self, fields: list, line_no: int) -> dict:
        if len(fields) != 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：应包含姓名、工号、参与积分、在职月数四个字段，"
                f"实际检测到{len(fields)}个字段。"
            )
        name, employee_id, points_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"第{line_no}行缺少姓名字段。")
        if not employee_id:
            raise EmployeeImportError(f"第{line_no}行缺少工号字段。")
        if not points_text:
            raise EmployeeImportError(f"第{line_no}行缺少参与积分字段。")
        if not tenure_text:
            raise EmployeeImportError(f"第{line_no}行缺少在职月数字段。")
        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeImportError(
                f"第{line_no}行工号格式错误：工号前两位应为部门代码数字。"
            )
        points = self._parse_integer(points_text, line_no, "参与积分")
        tenure = self._parse_integer(tenure_text, line_no, "在职月数")
        if points < 0:
            raise EmployeeImportError(f"第{line_no}行参与积分不能为负数。")
        if tenure < 0:
            raise EmployeeImportError(f"第{line_no}行在职月数不能为负数。")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_integer(text: str, line_no: int, field_name: str) -> int:
        if not re.fullmatch(r"[+-]?\d+", text):
            raise EmployeeImportError(
                f"第{line_no}行{field_name}格式错误：必须为整数，实际为“{text}”。"
            )
        return int(text)

    # ----------------------------------------------------------- statistics
    def build_summary(self, employees=None) -> dict:
        """Return summary statistics for ``employees`` (default: loaded list)."""
        staff = self.employees if employees is None else employees
        if not staff:
            return {
                "total_people": 0,
                "department_counts": {},
                "max_points": None,
                "min_points": None,
                "average_points": None,
            }
        points = [employee["score"] for employee in staff]
        department_counts = Counter(
            department_of(employee["employee_id"]) for employee in staff
        )
        return {
            "total_people": len(staff),
            "department_counts": dict(sorted(department_counts.items())),
            "max_points": max(points),
            "min_points": min(points),
            "average_points": sum(points) / len(points),
        }

    def print_summary(self) -> None:
        """Print summary statistics of the loaded employee list."""
        stats = self.build_summary()
        if stats["total_people"] == 0:
            print("No employee data loaded.")
            return
        total = stats["total_people"]
        print("=== Employee List Summary ===")
        print(f"Total people: {total}")
        print("Department headcount ratios:")
        for code, count in stats["department_counts"].items():
            print(f"  Dept {code}: {count} ({count / total * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['max_points']}")
        print(f"  Minimum: {stats['min_points']}")
        print(f"  Average: {stats['average_points']:.2f}")

    # -------------------------------------------------------- preview / query
    def preview(self, order: str = "desc", limit: int = PREVIEW_SIZE) -> list:
        """Return up to ``limit`` employees sorted by length of employment.

        ``order`` is "asc" or "desc".
        """
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(
            self.employees,
            key=lambda employee: employee["tenure"],
            reverse=(order == "desc"),
        )
        return ordered[:limit]

    def find_by_id(self, employee_id: str):
        """Return the employee with the exact ``employee_id`` or None."""
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
