"""Employee list management: import, statistics, preview and query."""

from __future__ import annotations

import datetime
from collections import Counter

from utils.file_utils import FileUtils

PREVIEW_SIZE = 10


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported. Message is in Chinese."""


class EmployeeManager:
    """Manages the imported employee list.

    Each employee is a dict with keys:
        name, employee_id, score (participation points), tenure (months of employment).
    """

    DELIMITERS = (",", ";", "\t")
    HEADER_KEYWORDS = ("name", "employee", "points", "tenure", "姓名", "工号", "积分", "工龄")

    def __init__(self) -> None:
        self.employees: list[dict] = []
        self.source_file: str = ""
        self.imported_at: datetime.datetime | None = None
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> int:
        """Import an employee file. Returns the number of records loaded.

        On any error an EmployeeImportError (Chinese message) is raised and the
        currently loaded list is left unchanged.
        """
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"无法读取文件: {exc}") from exc

        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.datetime.now()
        return len(employees)

    def parse_lines(self, lines: list[str]) -> list[dict]:
        employees: list[dict] = []
        seen_ids: set[str] = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff")
            if not line or line.startswith("#"):
                continue

            fields = self._split(line)
            if first_data_line:
                first_data_line = False
                if self._is_header(fields):
                    continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误: 每行必须包含姓名、工号、参与积分、工龄(月)四个字段，"
                    f"当前检测到{len(fields)}个字段。"
                )

            name, employee_id, points_text, tenure_text = fields

            if not name:
                raise EmployeeImportError(f"第{line_no}行字段缺失: 姓名为空。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行字段缺失: 工号为空。")
            if len(employee_id) < 2:
                raise EmployeeImportError(f"第{line_no}行工号格式错误: 工号长度至少为2位。")
            if not points_text:
                raise EmployeeImportError(f"第{line_no}行字段缺失: 参与积分为空。")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行字段缺失: 工龄(月)为空。")

            try:
                points = int(points_text)
            except ValueError as exc:
                raise EmployeeImportError(f"第{line_no}行格式错误: 参与积分必须为整数。") from exc
            try:
                tenure = int(tenure_text)
            except ValueError as exc:
                raise EmployeeImportError(f"第{line_no}行格式错误: 工龄(月)必须为整数。") from exc

            if points < 0:
                raise EmployeeImportError(f"第{line_no}行数据错误: 参与积分不能为负数。")
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行数据错误: 工龄(月)不能为负数。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行数据错误: 工号 {employee_id} 重复。")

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

    def _split(self, line: str) -> list[str]:
        for delimiter in self.DELIMITERS:
            if delimiter in line:
                return [part.strip() for part in line.split(delimiter)]
        return line.split()

    def _is_header(self, fields: list[str]) -> bool:
        lowered = " ".join(fields).lower()
        if not any(keyword in lowered for keyword in self.HEADER_KEYWORDS):
            return False
        return len(fields) < 3 or not self._is_int(fields[2])

    @staticmethod
    def _is_int(text: str) -> bool:
        try:
            int(text.strip())
            return True
        except ValueError:
            return False

    # -------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee_id: str) -> str:
        """Department code is the first 2 characters of the employee ID."""
        return employee_id[:2]

    def get_statistics(self) -> dict:
        total = len(self.employees)
        if total == 0:
            return {
                "total": 0,
                "departments": [],
                "score_max": 0,
                "score_min": 0,
                "score_avg": 0.0,
            }
        counts = Counter(self.department_of(e["employee_id"]) for e in self.employees)
        departments = [
            {"code": code, "headcount": count, "proportion": count / total}
            for code, count in sorted(counts.items())
        ]
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_statistics(self) -> None:
        if not self.employees:
            print("No employee data available.")
            return
        stats = self.get_statistics()
        print("\n--- Employee List Summary ---")
        print(f"Total number of people: {stats['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for dept in stats["departments"]:
            print(
                f"  Department {dept['code']}: {dept['headcount']} person(s), "
                f"{dept['proportion'] * 100:.2f}%"
            )
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    # ----------------------------------------------------------------- preview
    def preview(self, order: str = "desc") -> list[dict]:
        """Return the top 10 records sorted by length of employment.

        order: 'asc' for ascending, 'desc' for descending.
        """
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ordered[:PREVIEW_SIZE]

    def print_preview(self, order: str = "desc") -> None:
        records = self.preview(order)
        if not records:
            print("No employee data available.")
            return
        label = "ascending" if order == "asc" else "descending"
        print(f"\n--- Preview: top {len(records)} by length of employment ({label}) ---")
        for idx, emp in enumerate(records, start=1):
            print(
                f"{idx}. {emp['name']} | ID: {emp['employee_id']} | "
                f"Department: {self.department_of(emp['employee_id'])} | "
                f"Points: {emp['score']} | Tenure: {emp['tenure']} months"
            )

    # ------------------------------------------------------------------- query
    def query(self, employee_id: str) -> dict | None:
        target = (employee_id or "").strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
