"""Employee list management: import, statistics, preview and query."""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from utils.file_utils import FileUtils

PREVIEW_SIZE = 10

HEADER_KEYWORDS = {
    "name",
    "employee_id",
    "employeeid",
    "id",
    "points",
    "score",
    "tenure",
    "months",
    "participation_points",
    "length_of_employment",
    "姓名",
    "工号",
    "员工编号",
    "积分",
    "参与积分",
    "工龄",
    "在职月数",
}


class EmployeeImportError(Exception):
    """Raised when an employee list file cannot be imported."""


@dataclass
class Employee:
    """A single employee record."""

    name: str
    employee_id: str
    participation_points: int
    length_of_employment_months: int

    @property
    def department_code(self) -> str:
        """Department code parsed from the first 2 digits of the employee ID."""
        return self.employee_id[:2]

    def to_engine_dict(self) -> Dict[str, Any]:
        """Convert to the dict format expected by LotteryEngine."""
        return {
            "name": self.name,
            "employee_id": self.employee_id,
            "score": self.participation_points,
            "tenure": self.length_of_employment_months,
        }


class EmployeeList:
    """Holds an imported employee list and provides management functions."""

    def __init__(self) -> None:
        self.source_file: str = ""
        self.imported_at: Optional[datetime] = None
        self.employees: List[Employee] = []

    # ------------------------------------------------------------------ state
    def is_loaded(self) -> bool:
        return bool(self.employees)

    @property
    def total_count(self) -> int:
        return len(self.employees)

    @property
    def max_participation_points(self) -> int:
        return max((e.participation_points for e in self.employees), default=0)

    @property
    def min_participation_points(self) -> int:
        return min((e.participation_points for e in self.employees), default=0)

    @property
    def avg_participation_points(self) -> float:
        if not self.employees:
            return 0.0
        return sum(e.participation_points for e in self.employees) / len(self.employees)

    # ----------------------------------------------------------------- import
    def import_from_file(self, path: str) -> None:
        """Import employees from a CSV/text file.

        The previous list is kept unchanged if the import fails.
        """
        try:
            lines = FileUtils().read_lines(path)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError("无法读取文件，请检查文件路径和编码格式。导入已终止。") from exc

        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()

    def parse_lines(self, lines: List[str]) -> List[Employee]:
        """Parse raw lines into Employee records; raises EmployeeImportError on any problem."""
        employees: List[Employee] = []
        first_record_checked = False

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line)

            if not first_record_checked:
                first_record_checked = True
                if self._is_header(fields):
                    continue

            if len(fields) < 4 or any(f == "" for f in fields[:4]):
                raise EmployeeImportError(
                    f"第{line_no}行字段缺失：每行必须包含姓名、员工编号、参与积分、在职月数。导入已终止。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式不正确：应只包含4个字段，实际为{len(fields)}个字段。导入已终止。"
                )

            name, employee_id, points_text, months_text = fields
            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"第{line_no}行员工编号格式不正确：员工编号至少需要2位字符。导入已终止。"
                )

            points = self._parse_non_negative_int(points_text, "参与积分", line_no)
            months = self._parse_non_negative_int(months_text, "在职月数", line_no)
            employees.append(Employee(name, employee_id, points, months))

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。导入已终止。")
        return employees

    @staticmethod
    def _split_fields(line: str) -> List[str]:
        if "\t" in line:
            parts = line.split("\t")
        elif "," in line:
            parts = line.split(",")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _is_header(fields: List[str]) -> bool:
        normalized = {f.strip().lower().replace(" ", "_") for f in fields}
        return any(f in HEADER_KEYWORDS for f in normalized)

    @staticmethod
    def _parse_non_negative_int(text: str, label: str, line_no: int) -> int:
        try:
            value = int(text)
        except ValueError as exc:
            raise EmployeeImportError(
                f"第{line_no}行的{label}必须为整数，当前值为'{text}'。导入已终止。"
            ) from exc
        if value < 0:
            raise EmployeeImportError(
                f"第{line_no}行的{label}必须为非负整数，当前值为'{text}'。导入已终止。"
            )
        return value

    # ------------------------------------------------------------- statistics
    def get_department_ratios(self) -> List[Tuple[str, int, float]]:
        """Return (department code, headcount, headcount ratio) sorted by code."""
        counts = Counter(e.department_code for e in self.employees)
        total = self.total_count
        return [(code, counts[code], counts[code] / total) for code in sorted(counts)]

    def get_summary(self) -> Dict[str, Any]:
        """Return summary statistics for the imported list."""
        return {
            "total": self.total_count,
            "department_ratios": self.get_department_ratios(),
            "max": self.max_participation_points,
            "min": self.min_participation_points,
            "avg": self.avg_participation_points,
        }

    # ---------------------------------------------------------- preview/query
    def preview(self, descending: bool = True) -> List[Employee]:
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(
            self.employees,
            key=lambda e: e.length_of_employment_months,
            reverse=descending,
        )
        return ordered[:PREVIEW_SIZE]

    def query_by_id(self, employee_id: str) -> Optional[Employee]:
        """Return the employee with the exact employee ID, or None."""
        target = employee_id.strip()
        for employee in self.employees:
            if employee.employee_id == target:
                return employee
        return None

    def to_engine_dicts(self) -> List[Dict[str, Any]]:
        """Return all employees as dicts for the lottery engine and reports."""
        return [e.to_engine_dict() for e in self.employees]
