"""Employee list import, statistics, preview and query."""

import re

from utils.file_utils import FileUtils


HEADER_KEYWORDS = {
    "name", "employee_id", "employee id", "id", "points", "tenure",
    "姓名", "员工编号", "工号", "参与积分", "在职月数",
}


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


class EmployeeManager:
    """Manages the employee list used for lottery draws."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self._file_utils = FileUtils()
        self._employees = []

    @property
    def employees(self) -> list:
        """Return a shallow copy of the current employee list."""
        return list(self._employees)

    def has_employees(self) -> bool:
        return bool(self._employees)

    def import_from_file(self, path: str) -> int:
        """Import employees from a CSV/text file. Returns the number imported.

        The existing list is replaced only if the whole file is valid.
        """
        try:
            lines = self._file_utils.read_text_lines(path)
        except (OSError, ValueError) as error:
            raise EmployeeImportError(f"无法读取文件: {error}") from error
        employees = self.parse_lines(lines)
        self._employees = employees
        return len(employees)

    def parse_lines(self, lines) -> list:
        """Parse raw text lines into employee dictionaries."""
        employees = []
        seen_ids = set()
        header_checked = False

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").replace("，", ",")
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line)

            if not header_checked:
                header_checked = True
                if any(field.lower() in HEADER_KEYWORDS for field in fields):
                    continue

            employee = self._parse_record(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行: 员工编号 {employee['employee_id']} 重复"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录")
        return employees

    @staticmethod
    def _split_fields(line: str) -> list:
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _parse_record(self, fields: list, line_no: int) -> dict:
        if len(fields) < 4:
            raise EmployeeImportError(
                f"第{line_no}行: 字段缺失，需要 姓名、员工编号、参与积分、在职月数 共4个字段"
                f"(实际 {len(fields)} 个)"
            )
        if len(fields) > 4:
            raise EmployeeImportError(
                f"第{line_no}行: 格式错误，字段过多(应为4个字段，实际 {len(fields)} 个)"
            )

        name, employee_id, points_text, tenure_text = fields
        if not name or not employee_id or not points_text or not tenure_text:
            raise EmployeeImportError(f"第{line_no}行: 字段缺失，存在空字段")

        if not re.fullmatch(r"\d{2,}", employee_id):
            raise EmployeeImportError(
                f"第{line_no}行: 员工编号格式错误(应为至少2位数字，实际 '{employee_id}')"
            )

        points = self._parse_non_negative_int(points_text, "参与积分", line_no)
        tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)

        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_non_negative_int(text: str, label: str, line_no: int) -> int:
        if not re.fullmatch(r"\d+", text):
            raise EmployeeImportError(
                f"第{line_no}行: {label}格式错误，必须为非负整数(实际 '{text}')"
            )
        return int(text)

    def get_statistics(self) -> dict:
        """Return summary statistics for the employee list."""
        total = len(self._employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": 0,
                "score_min": 0,
                "score_avg": 0.0,
            }

        dept_counts = {}
        for employee in self._employees:
            dept = employee["employee_id"][:2]
            dept_counts[dept] = dept_counts.get(dept, 0) + 1

        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in dept_counts.items()
        }
        scores = [employee["score"] for employee in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self) -> str:
        """Return a human-readable statistics summary."""
        if not self._employees:
            return "暂无员工数据"

        stats = self.get_statistics()
        lines = [
            "=== 员工名单统计 ===",
            f"员工总人数: {stats['total']}",
            "部门人数占比 (部门取工号前2位):",
        ]
        for dept, info in sorted(stats["departments"].items()):
            lines.append(f"  部门 {dept}: {info['count']} 人 ({info['ratio']:.2%})")
        lines.append(
            f"参与积分 - 最大值: {stats['score_max']}, "
            f"最小值: {stats['score_min']}, 平均值: {stats['score_avg']:.2f}"
        )
        return "\n".join(lines)

    def preview(self, descending: bool = False) -> list:
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[: self.PREVIEW_SIZE]]

    def query_by_id(self, employee_id: str):
        """Return the employee with the exact ID, or None."""
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None

    @staticmethod
    def format_records(records, title: str = "") -> str:
        """Format employee records as a text table."""
        lines = []
        if title:
            lines.append(f"--- {title} ---")
        if not records:
            lines.append("(无记录)")
            return "\n".join(lines)

        lines.append(
            f"{'No.':>4}  {'Name':<12}{'Employee ID':<14}{'Points':>8}{'Tenure(m)':>11}  Dept"
        )
        for index, employee in enumerate(records, start=1):
            lines.append(
                f"{index:>4}  {employee['name']:<12}{employee['employee_id']:<14}"
                f"{employee['score']:>8}{employee['tenure']:>11}  {employee['employee_id'][:2]}"
            )
        return "\n".join(lines)
