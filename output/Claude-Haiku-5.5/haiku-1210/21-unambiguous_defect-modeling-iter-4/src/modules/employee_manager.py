"""Employee list import, statistics, preview and query."""

import os
import re
from collections import Counter
from datetime import datetime

from modules.models import Employee


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


_INT_PATTERN = re.compile(r"^[0-9]+$")
_DIGIT_PATTERN = re.compile(r"^[0-9]+$")
_HEADER_NAMES = {"name", "姓名"}


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self):
        self._employees: list[Employee] = []
        self.source_file_name: str | None = None
        self.imported_at: datetime | None = None

    # ------------------------------------------------------------ state
    @property
    def employees(self) -> list[Employee]:
        return list(self._employees)

    def is_loaded(self) -> bool:
        return bool(self._employees)

    def count(self) -> int:
        return len(self._employees)

    # ------------------------------------------------------------ import
    def import_file(self, file_path: str) -> list[Employee]:
        """Import a CSV/text employee list.

        Each non-empty line must contain: name, employee ID, participation
        points (non-negative integer), length of employment in months
        (non-negative integer). Fields may be separated by commas (full-width
        comma accepted), tabs or whitespace. An optional header line is skipped.
        Any format problem raises EmployeeImportError with a Chinese message.
        """
        path = (file_path or "").strip().strip('"').strip("'")
        if not path:
            raise EmployeeImportError("文件路径不能为空。")
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")

        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except UnicodeDecodeError:
            raise EmployeeImportError("文件编码无效，请使用UTF-8编码保存文件。")
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}")

        employees: list[Employee] = []
        seen_ids: set[str] = set()

        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue
            fields = self._split_fields(line)

            if line_no == 1 and fields and fields[0].lower() in _HEADER_NAMES:
                continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：每行必须包含4个字段"
                    f"（姓名、员工编号、参与积分、工龄月数），当前为{len(fields)}个字段。"
                )

            name, employee_id, points_text, tenure_text = fields

            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少姓名字段。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行缺少员工编号字段。")
            if len(employee_id) < 2 or not _DIGIT_PATTERN.match(employee_id[:2]):
                raise EmployeeImportError(
                    f"第{line_no}行员工编号格式错误：前两位必须为数字（用于识别部门）。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行员工编号重复：{employee_id}。")
            seen_ids.add(employee_id)

            points = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄月数")

            employees.append(Employee(name, employee_id, points, tenure))

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")

        self._employees = employees
        self.source_file_name = os.path.basename(path)
        self.imported_at = datetime.now()
        return list(employees)

    @staticmethod
    def _split_fields(line: str) -> list[str]:
        normalized = line.replace("，", ",")
        if "," in normalized:
            parts = normalized.split(",")
        elif "\t" in normalized:
            parts = normalized.split("\t")
        else:
            parts = normalized.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _parse_non_negative_int(text: str, line_no: int, field_name: str) -> int:
        if not text:
            raise EmployeeImportError(f"第{line_no}行缺少{field_name}字段。")
        if not _INT_PATTERN.match(text):
            raise EmployeeImportError(
                f"第{line_no}行{field_name}格式错误：必须为非负整数，当前为“{text}”。"
            )
        return int(text)

    # ------------------------------------------------------------ statistics
    def build_summary(self) -> dict:
        """Return summary statistics for the loaded list."""
        total = len(self._employees)
        if total == 0:
            return {
                "total": 0,
                "departments": [],
                "max_points": None,
                "min_points": None,
                "mean_points": None,
            }
        counts = Counter(employee.department_code for employee in self._employees)
        departments = [
            (code, count, count / total) for code, count in sorted(counts.items())
        ]
        points = [employee.participation_points for employee in self._employees]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(points),
            "min_points": min(points),
            "mean_points": sum(points) / total,
        }

    def format_summary(self) -> str:
        if not self._employees:
            return "尚未导入员工名单。"
        summary = self.build_summary()
        lines = [
            "=== 员工名单统计 ===",
            f"数据来源文件: {self.source_file_name}",
            f"导入时间: {self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"员工总人数: {summary['total']}",
            "部门人数及占比（按员工编号前两位）:",
        ]
        for code, count, ratio in summary["departments"]:
            lines.append(f"  部门 {code}: {count} 人 ({ratio:.2%})")
        lines.extend(
            [
                "参与积分分布:",
                f"  最大值: {summary['max_points']}",
                f"  最小值: {summary['min_points']}",
                f"  平均值: {summary['mean_points']:.2f}",
            ]
        )
        return "\n".join(lines)

    # ------------------------------------------------------------ preview / query
    def preview(self, order: str = "desc", limit: int = 10) -> list[Employee]:
        """Return up to `limit` employees sorted by length of employment."""
        if order not in ("asc", "desc"):
            raise ValueError("排序方式必须为 asc 或 desc。")
        reverse = order == "desc"
        ordered = sorted(
            self._employees,
            key=lambda e: (e.length_of_employment_months, e.employee_id),
            reverse=reverse,
        )
        if reverse:
            ordered = sorted(
                self._employees,
                key=lambda e: e.length_of_employment_months,
                reverse=True,
            )
        return ordered[:limit]

    def find_by_id(self, employee_id: str) -> Employee | None:
        target = (employee_id or "").strip()
        for employee in self._employees:
            if employee.employee_id == target:
                return employee
        return None

    def to_engine_list(self) -> list[dict]:
        return [employee.to_engine_dict() for employee in self._employees]
