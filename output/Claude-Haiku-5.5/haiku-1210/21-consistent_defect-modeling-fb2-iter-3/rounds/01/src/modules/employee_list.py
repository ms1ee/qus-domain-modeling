"""Employee list management: import, validation, statistics and queries."""

import os
from datetime import datetime

from utils.file_utils import FileUtils


HEADER_KEYWORDS = (
    "name", "姓名", "id", "employee", "工号", "员工编号",
    "points", "积分", "tenure", "工龄", "月",
)


def department_code(employee_id: str) -> str:
    """Department code is parsed from the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeImportError(Exception):
    """Raised when an employee file cannot be imported. The message is in Chinese."""


class EmployeeList:
    """Holds the imported employee list and provides statistics and queries."""

    FIELD_SEPARATORS = (",", "，", ";", "\t")

    def __init__(self):
        self.source_file = None
        self.imported_at = None
        self.employees = []
        self._file_utils = FileUtils()

    @property
    def total_count(self) -> int:
        return len(self.employees)

    def import_file(self, path: str) -> int:
        """Import employees from a CSV/text file. Returns the number of imported employees."""
        if not path or not self._file_utils.file_exists(path):
            raise EmployeeImportError(f"导入失败：文件不存在或不是有效文件：{path}")
        try:
            lines = self._file_utils.read_text_lines(path)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件（{exc}）。") from exc
        employees = self.parse_lines(lines)
        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。")
        self.employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(employees)

    def parse_lines(self, lines) -> list:
        """Parse raw text lines into employee dictionaries."""
        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)
            if first_record:
                first_record = False
                if self._is_header(fields):
                    continue
            if len(fields) < 4:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行格式错误，缺少字段"
                    "（需要：姓名、员工编号、参与积分、在职月数）。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行格式错误，字段数量过多（应为4个字段）。"
                )
            name, employee_id, points_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"导入失败：第{line_no}行缺少姓名。")
            if not employee_id:
                raise EmployeeImportError(f"导入失败：第{line_no}行缺少员工编号。")
            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行员工编号格式错误（至少需要2位字符）：{employee_id}"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行员工编号重复：{employee_id}"
                )
            score = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "在职月数")
            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })
        return employees

    def _split_fields(self, line: str) -> list:
        for separator in self.FIELD_SEPARATORS:
            if separator in line:
                return [field.strip() for field in line.split(separator)]
        return line.split()

    def _is_header(self, fields) -> bool:
        if len(fields) < 3:
            return False
        try:
            int(fields[2])
            return False
        except ValueError:
            pass
        joined = " ".join(fields).lower()
        return any(keyword in joined for keyword in HEADER_KEYWORDS)

    @staticmethod
    def _parse_non_negative_int(text: str, line_no: int, label: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行{label}必须为整数，实际为：{text}"
            ) from None
        if value < 0:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行{label}必须为非负整数，实际为：{value}"
            )
        return value

    def department_statistics(self) -> list:
        """Return department headcount and ratio, sorted by department code."""
        total = self.total_count
        counts = {}
        for employee in self.employees:
            code = department_code(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        return [
            {
                "code": code,
                "headcount": counts[code],
                "ratio": counts[code] / total if total else 0.0,
            }
            for code in sorted(counts)
        ]

    def points_statistics(self) -> dict:
        """Return max, min and average participation points."""
        if not self.employees:
            return {"max": 0, "min": 0, "average": 0.0}
        points = [employee["score"] for employee in self.employees]
        return {
            "max": max(points),
            "min": min(points),
            "average": sum(points) / len(points),
        }

    def preview_by_tenure(self, descending: bool = False, limit: int = 10) -> list:
        """Return up to `limit` records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(employee) for employee in ordered[:limit]]

    def find_by_id(self, employee_id: str):
        """Exact match query by employee ID. Returns a copy of the record or None."""
        key = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == key:
                return dict(employee)
        return None
