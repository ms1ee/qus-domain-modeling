"""Employee list import, statistics, preview and query."""

import os
import re
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


def get_department_code(employee_id: str) -> str:
    """Return the department code, i.e. the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeManager:
    """Imports and manages the employee list."""

    HEADER_NAMES = {"name", "姓名"}
    DELIMITER_PATTERN = re.compile(r"[,，\t;；]")
    INTEGER_PATTERN = re.compile(r"\d+")

    def __init__(self) -> None:
        self._file_utils = FileUtils()
        self._employees: list[dict] = []
        self._source_path: str | None = None
        self._imported_at: datetime | None = None

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
    @property
    def employees(self) -> list[dict]:
        return list(self._employees)

    @property
    def source_path(self) -> str | None:
        return self._source_path

    @property
    def imported_at(self) -> datetime | None:
        return self._imported_at

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path: str) -> int:
        """Import an employee list file. Returns the number of imported employees."""
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            content = self._file_utils.read_text(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc

        employees = self.parse_content(content)
        self._employees = employees
        self._source_path = os.path.abspath(path)
        self._imported_at = datetime.now()
        return len(employees)

    def parse_content(self, content: str) -> list[dict]:
        """Parse the text content of an employee list."""
        records: list[dict] = []
        seen_ids: set[str] = set()
        first_record = True

        for line_no, raw_line in enumerate(content.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)

            if first_record:
                first_record = False
                if fields and fields[0].strip().lower() in self.HEADER_NAMES:
                    continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第 {line_no} 行格式错误：应包含姓名、工号、参与积分、在职月数四个字段，"
                    f"实际为 {len(fields)} 个字段。"
                )

            record = self._parse_record(fields, line_no)
            if record["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第 {line_no} 行工号重复：{record['employee_id']}。"
                )
            seen_ids.add(record["employee_id"])
            records.append(record)

        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return records

    def _split_fields(self, line: str) -> list[str]:
        if self.DELIMITER_PATTERN.search(line):
            return [part.strip() for part in self.DELIMITER_PATTERN.split(line)]
        return line.split()

    def _parse_record(self, fields: list[str], line_no: int) -> dict:
        name, employee_id, points_text, tenure_text = fields

        if not name:
            raise EmployeeImportError(f"第 {line_no} 行：姓名缺失。")
        if not employee_id:
            raise EmployeeImportError(f"第 {line_no} 行：工号缺失。")
        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeImportError(
                f"第 {line_no} 行：工号格式错误，工号前两位应为数字部门代码。"
            )
        if not points_text:
            raise EmployeeImportError(f"第 {line_no} 行：参与积分缺失。")
        if not tenure_text:
            raise EmployeeImportError(f"第 {line_no} 行：在职月数缺失。")

        points = self._parse_non_negative_int(points_text, "参与积分", line_no)
        tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)

        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    def _parse_non_negative_int(self, text: str, field: str, line_no: int) -> int:
        if not self.INTEGER_PATTERN.fullmatch(text):
            raise EmployeeImportError(f"第 {line_no} 行：{field}必须为非负整数，实际为“{text}”。")
        return int(text)

    # ------------------------------------------------------------------
    # Statistics, preview, query
    # ------------------------------------------------------------------
    def build_statistics(self) -> dict:
        """Compute total count, department ratios and points distribution."""
        total = len(self._employees)
        if total == 0:
            return {"total": 0, "departments": {}, "score_max": 0,
                    "score_min": 0, "score_avg": 0.0}

        counts: dict[str, int] = {}
        for employee in self._employees:
            code = get_department_code(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1

        departments = {
            code: {"headcount": counts[code], "ratio": counts[code] / total}
            for code in sorted(counts)
        }
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self) -> str:
        """Return a human-readable (Chinese) statistics summary."""
        stats = self.build_statistics()
        if stats["total"] == 0:
            return "暂无员工数据。"
        lines = [
            "==== 员工名单统计 ====",
            f"员工总人数：{stats['total']}",
            "部门人数及占比（部门代码取工号前两位）：",
        ]
        for code, info in stats["departments"].items():
            lines.append(f"  部门 {code}：{info['headcount']} 人，占比 {info['ratio'] * 100:.2f}%")
        lines.append("参与积分分布：")
        lines.append(f"  最大值：{stats['score_max']}")
        lines.append(f"  最小值：{stats['score_min']}")
        lines.append(f"  平均值：{stats['score_avg']:.2f}")
        return "\n".join(lines)

    def preview_by_tenure(self, descending: bool = False) -> list[dict]:
        """Return up to 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:10]

    def find_by_id(self, employee_id: str) -> dict | None:
        """Return the employee with the exact employee ID, or None."""
        target = (employee_id or "").strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return employee
        return None
