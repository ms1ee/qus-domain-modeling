"""Employee list import, statistics, preview and query."""

import csv
import datetime
import os
import re
from typing import List, Optional

from modules.employee import Employee


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported."""


# Words that identify an optional header line in the employee file.
HEADER_KEYWORDS = {
    "name", "employeeid", "employee_id", "id", "points", "score",
    "tenure", "months", "length",
    "姓名", "工号", "员工编号", "积分", "参与积分", "工龄", "司龄", "在职月数",
}

# Employee IDs must start with two digits (department code) and contain only alphanumerics.
EMPLOYEE_ID_PATTERN = re.compile(r"\d{2}[0-9A-Za-z]*")


class EmployeeList:
    """Holds the imported employee list and provides management operations."""

    def __init__(self):
        self._employees: List[Employee] = []
        self.source_file_path: Optional[str] = None
        self.imported_at: Optional[datetime.datetime] = None

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path: str) -> int:
        """Import employees from a CSV/text file.

        The state is only updated when the whole file is valid.
        Returns the number of imported employees.
        Raises EmployeeImportError with a Chinese message on failure.
        """
        path = path.strip().strip('"').strip("'")
        if not path:
            raise EmployeeImportError("未提供文件路径。")
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")

        lines = self._read_lines(path)
        employees = self.parse_lines(lines)

        self._employees = employees
        self.source_file_path = os.path.abspath(path)
        self.imported_at = datetime.datetime.now()
        return len(employees)

    @staticmethod
    def _read_lines(path: str) -> List[str]:
        """Read file lines trying UTF-8 first and GBK as a fallback."""
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.readlines()
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                raise EmployeeImportError(f"无法读取文件：{exc}") from exc
        raise EmployeeImportError("文件编码无法识别，请使用 UTF-8 或 GBK 编码。")

    @staticmethod
    def _split_line(line: str) -> List[str]:
        """Split a line by comma, tab or whitespace, honouring quoted CSV fields."""
        if "," in line:
            fields = next(csv.reader([line], delimiter=","))
        elif "\t" in line:
            fields = next(csv.reader([line], delimiter="\t"))
        else:
            fields = line.split()
        return [field.strip() for field in fields]

    def parse_lines(self, lines: List[str]) -> List[Employee]:
        """Parse raw text lines into Employee objects, validating every field."""
        employees: List[Employee] = []
        seen_ids = {}
        header_checked = False

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue

            fields = self._split_line(line)

            if not header_checked:
                header_checked = True
                if any(field.lower() in HEADER_KEYWORDS for field in fields):
                    continue

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行字段缺失：每行必须包含姓名、工号、参与积分、工龄4个字段。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段数量超过4个，应为姓名、工号、参与积分、工龄。"
                )

            name, employee_id, points_text, tenure_text = fields

            if not name:
                raise EmployeeImportError(f"第{line_no}行姓名为空。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行工号为空。")
            if not EMPLOYEE_ID_PATTERN.fullmatch(employee_id):
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号必须以两位数字开头，且仅包含字母和数字（{employee_id}）。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行工号重复：{employee_id}（首次出现于第{seen_ids[employee_id]}行）。"
                )

            points = self._parse_non_negative_int(points_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "工龄（月）", line_no)

            seen_ids[employee_id] = line_no
            employees.append(Employee(name, employee_id, points, tenure))

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _parse_non_negative_int(text: str, label: str, line_no: int) -> int:
        """Parse a non-negative integer field, raising a Chinese error on failure."""
        if not text:
            raise EmployeeImportError(f"第{line_no}行字段缺失：{label}为空。")
        try:
            value = int(text)
        except ValueError as exc:
            raise EmployeeImportError(
                f"第{line_no}行{label}格式错误：'{text}' 不是整数。"
            ) from exc
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行{label}格式错误：必须为非负整数。")
        return value

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def employees(self) -> List[Employee]:
        """Return a copy of the employee list."""
        return list(self._employees)

    @property
    def total_count(self) -> int:
        return len(self._employees)

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def get_summary(self) -> dict:
        """Compute headcount, department ratios and points distribution."""
        total = len(self._employees)
        counts = {}
        for employee in self._employees:
            code = employee.department_code
            counts[code] = counts.get(code, 0) + 1

        departments = [
            {"code": code, "headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        ]

        if total == 0:
            return {
                "total": 0,
                "departments": [],
                "points_max": 0,
                "points_min": 0,
                "points_avg": 0.0,
            }

        points = [employee.participation_points for employee in self._employees]
        return {
            "total": total,
            "departments": departments,
            "points_max": max(points),
            "points_min": min(points),
            "points_avg": sum(points) / total,
        }

    def format_summary(self) -> str:
        """Return a human-readable statistics summary (Chinese)."""
        summary = self.get_summary()
        lines = ["===== 员工名单统计摘要 =====", f"员工总人数：{summary['total']}"]
        if summary["total"] == 0:
            lines.append("暂无员工数据。")
            return "\n".join(lines)

        lines.append("部门人数及占比（部门代码取工号前两位）：")
        for dept in summary["departments"]:
            lines.append(
                f"  部门 {dept['code']}：{dept['headcount']} 人，占比 {dept['ratio'] * 100:.2f}%"
            )
        lines.append("参与积分分布：")
        lines.append(f"  最高：{summary['points_max']}")
        lines.append(f"  最低：{summary['points_min']}")
        lines.append(f"  平均：{summary['points_avg']:.2f}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview_by_tenure(self, ascending: bool = False, limit: int = 10) -> List[Employee]:
        """Return the top records sorted by length of employment.

        ascending=False returns the longest-serving employees first.
        """
        ordered = sorted(
            self._employees,
            key=lambda employee: employee.length_of_employment_months,
            reverse=not ascending,
        )
        return ordered[:limit]

    def find_by_id(self, employee_id: str) -> Optional[Employee]:
        """Return the employee with the exact employee ID, or None."""
        target = employee_id.strip()
        for employee in self._employees:
            if employee.employee_id == target:
                return employee
        return None
