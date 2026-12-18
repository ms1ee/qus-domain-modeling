"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee file cannot be imported (message in Chinese)."""


class EmployeeManager:
    """Manages the loaded employee list."""

    PREVIEW_SIZE = 10
    HEADER_NAMES = {"name", "姓名"}

    def __init__(self):
        self._employees: list[dict] = []
        self._file_utils = FileUtils()

    @property
    def employees(self) -> list[dict]:
        """A shallow copy of the loaded employee list."""
        return list(self._employees)

    def import_file(self, path: str) -> int:
        """Import employees from a CSV/text file and return the record count."""
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}")
        except ValueError:
            raise EmployeeImportError("文件编码无法识别，请使用 UTF-8 或 GBK 编码。")
        self._employees = self.parse_lines(lines)
        return len(self._employees)

    def parse_lines(self, lines: list[str]) -> list[dict]:
        """Parse raw lines into employee dictionaries.

        Each record must contain: name, employee ID, participation points
        (integer) and length of employment in months (integer).
        """
        employees: list[dict] = []
        seen_ids: set[str] = set()
        first_record_checked = False

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue
            fields = self._split_fields(line)

            if not first_record_checked:
                first_record_checked = True
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue  # optional header line

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：每行必须包含 姓名、工号、参与积分、入职月数 "
                    f"四个字段，当前为 {len(fields)} 个字段。"
                )
            name, employee_id, score_text, tenure_text = fields

            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少姓名字段。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行缺少工号字段。")
            if len(employee_id) < 2:
                raise EmployeeImportError(f"第{line_no}行工号长度不足（至少需要2位）。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{employee_id}。")
            if not score_text:
                raise EmployeeImportError(f"第{line_no}行缺少参与积分字段。")
            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行参与积分必须为整数：{score_text}。")
            if score < 0:
                raise EmployeeImportError(f"第{line_no}行参与积分不能为负数。")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行缺少入职月数字段。")
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行入职月数必须为整数：{tenure_text}。")
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行入职月数不能为负数。")

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(line: str) -> list[str]:
        parts = [p.strip() for p in re.split(r"[,\t，]", line)]
        if len(parts) == 1:
            parts = line.split()
        return parts

    def summary_lines(self) -> list[str]:
        """Summary statistics: total, department ratios, points distribution."""
        employees = self._employees
        if not employees:
            return ["No employee data loaded."]
        total = len(employees)
        dept_counts = Counter(e["employee_id"][:2] for e in employees)
        lines = [f"Total employees: {total}", "Department headcount ratios:"]
        for dept in sorted(dept_counts):
            count = dept_counts[dept]
            lines.append(f"  Department {dept}: {count} ({count / total * 100:.2f}%)")
        scores = [e["score"] for e in employees]
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {max(scores)}")
        lines.append(f"  Minimum: {min(scores)}")
        lines.append(f"  Average: {sum(scores) / total:.2f}")
        return lines

    def preview(self, descending: bool = False) -> list[dict]:
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[:self.PREVIEW_SIZE]]

    def query_by_id(self, employee_id: str) -> dict | None:
        """Return the employee with the exact employee ID, or None."""
        target = employee_id.strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
