"""Employee list import, statistics, preview and query."""

import re
from collections import Counter
from typing import Dict, List, Optional

from utils.file_utils import FileUtils


class EmployeeImportError(ValueError):
    """Raised when the employee list file is missing fields or malformed."""


class EmployeeManager:
    """Manages the employee list: import, statistics, preview and query."""

    FIELD_SEPARATOR = re.compile(r"[,\t;，；]")
    HEADER_NAMES = ("name", "姓名")
    PREVIEW_SIZE = 10

    def __init__(self, file_utils: Optional[FileUtils] = None):
        self._file_utils = file_utils or FileUtils()

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def load_from_file(self, path: str) -> List[Dict]:
        """Load employees from a CSV/TXT file.

        Each record: name, employee ID, participation points (integer),
        length of employment in months (integer).
        """
        lines = self._file_utils.read_text(path)
        return self.parse_lines(lines)

    def parse_lines(self, lines: List[str]) -> List[Dict]:
        """Parse raw text lines into employee dictionaries."""
        employees: List[Dict] = []
        seen_ids = set()
        first_record = True

        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue

            fields = [field.strip() for field in self.FIELD_SEPARATOR.split(line)]

            if first_record and fields[0].lower() in self.HEADER_NAMES:
                first_record = False
                continue
            first_record = False

            if len(fields) < 4 or not all(fields[:4]):
                raise EmployeeImportError(
                    f"第{lineno}行字段缺失：每行必须包含 姓名、工号、参与积分、工作年限 四个字段。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(f"第{lineno}行格式错误：字段数量超过4个。")

            name, employee_id, score_text, tenure_text = fields

            if not re.fullmatch(r"\d{2}[0-9A-Za-z]*", employee_id):
                raise EmployeeImportError(
                    f"第{lineno}行工号格式错误：工号必须以两位数字开头（前两位为部门编码）。"
                )
            if not re.fullmatch(r"[+-]?\d+", score_text):
                raise EmployeeImportError(f"第{lineno}行参与积分格式错误：必须为整数。")
            if not re.fullmatch(r"\d+", tenure_text):
                raise EmployeeImportError(
                    f"第{lineno}行工作年限格式错误：必须为非负整数（单位：月）。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{lineno}行工号重复：{employee_id}。")
            seen_ids.add(employee_id)

            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": int(score_text),
                    "tenure": int(tenure_text),
                }
            )

        if not employees:
            raise EmployeeImportError("名单中没有有效的员工记录。")
        return employees

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    @staticmethod
    def department_of(employee: Dict) -> str:
        """Department code: first two digits of the employee ID."""
        return str(employee["employee_id"])[:2]

    def summary(self, employees: List[Dict]) -> str:
        """Build summary statistics text."""
        total = len(employees)
        if total == 0:
            return "名单为空，无统计信息。"

        counts = Counter(self.department_of(e) for e in employees)
        scores = [e["score"] for e in employees]

        lines = [
            "=== 员工名单统计 ===",
            f"员工总人数：{total}",
            "部门人数占比：",
        ]
        for dept in sorted(counts):
            count = counts[dept]
            lines.append(f"  部门 {dept}：{count} 人（{count / total * 100:.2f}%）")
        lines.append(
            f"参与积分  最大值：{max(scores)}  最小值：{min(scores)}  "
            f"平均值：{sum(scores) / total:.2f}"
        )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Preview and query
    # ------------------------------------------------------------------
    def preview(self, employees: List[Dict], descending: bool = False) -> List[Dict]:
        """Top 10 records sorted by length of employment."""
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def query_by_id(self, employees: List[Dict], employee_id: str) -> Optional[Dict]:
        """Return the employee with the exact employee ID, or None."""
        target = (employee_id or "").strip()
        for employee in employees:
            if employee["employee_id"] == target:
                return employee
        return None

    @staticmethod
    def format_row(employee: Dict) -> str:
        """Single-line textual representation of an employee."""
        return (
            f"{employee['name']} | 工号 {employee['employee_id']} | "
            f"部门 {EmployeeManager.department_of(employee)} | "
            f"积分 {employee['score']} | 工龄 {employee['tenure']} 个月"
        )
