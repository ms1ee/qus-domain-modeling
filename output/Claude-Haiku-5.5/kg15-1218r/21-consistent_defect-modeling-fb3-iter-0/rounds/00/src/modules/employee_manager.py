"""Employee list import, statistics, preview and query."""

import os
from datetime import datetime
from typing import Optional

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported. Messages are in Chinese."""


HEADER_KEYWORDS = {
    "name", "姓名", "employee id", "employee_id", "employeeid", "工号",
    "员工编号", "员工工号", "points", "participation points", "积分",
    "参与积分", "tenure", "length of employment", "工龄", "工龄(月)",
    "司龄", "工作年限",
}


class EmployeeManager:
    """Holds the imported employee list and provides statistics and queries."""

    PREVIEW_SIZE = 10

    def __init__(self, file_utils: Optional[FileUtils] = None):
        self._file_utils = file_utils or FileUtils()
        self._employees: list[dict] = []
        self.source_file: Optional[str] = None
        self.imported_at: Optional[datetime] = None

    # ------------------------------------------------------------------ state
    @property
    def employees(self) -> list[dict]:
        """List of employee dicts (keys: name, employee_id, score, tenure)."""
        return list(self._employees)

    def is_loaded(self) -> bool:
        return bool(self._employees)

    def _require_loaded(self) -> None:
        if not self._employees:
            raise RuntimeError("No employee list loaded. Please import one first.")

    # ----------------------------------------------------------------- import
    def import_file(self, path: str) -> int:
        """Import a CSV/text employee list and return the number of records.

        Each line must contain: name, employee ID, participation points (integer),
        length of employment in months (integer). Separators: comma, tab, semicolon
        or whitespace. An optional header line is skipped.
        """
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc

        records: list[dict] = []
        seen_ids: set[str] = set()
        first_data_line = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_data_line:
                first_data_line = False
                if self._is_header(fields):
                    continue
            record = self._parse_record(fields, line_no)
            if record["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行：员工编号 {record['employee_id']} 重复"
                )
            seen_ids.add(record["employee_id"])
            records.append(record)

        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录")

        self._employees = records
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(records)

    @staticmethod
    def _split_fields(line: str) -> list[str]:
        for separator in ("\t", ",", ";", "，"):
            if separator in line:
                parts = [part.strip() for part in line.split(separator)]
                break
        else:
            parts = line.split()
        while parts and parts[-1] == "":
            parts.pop()
        return parts

    @staticmethod
    def _is_header(fields: list[str]) -> bool:
        return any(field.strip().lower() in HEADER_KEYWORDS for field in fields)

    def _parse_record(self, fields: list[str], line_no: int) -> dict:
        if len(fields) < 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：字段缺失（每行需包含姓名、员工编号、参与积分、工龄月数）"
            )
        if len(fields) > 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：字段数量过多（每行应包含4个字段）"
            )
        name, employee_id, points_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"第{line_no}行格式错误：姓名不能为空")
        if not employee_id:
            raise EmployeeImportError(f"第{line_no}行格式错误：员工编号不能为空")
        points = self._parse_non_negative_int(points_text, "参与积分", line_no)
        tenure = self._parse_non_negative_int(tenure_text, "工龄(月)", line_no)
        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_non_negative_int(text: str, field_name: str, line_no: int) -> int:
        if not text:
            raise EmployeeImportError(f"第{line_no}行格式错误：{field_name}不能为空")
        try:
            value = int(text)
        except ValueError as exc:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：{field_name}必须为整数（当前值：{text}）"
            ) from exc
        if value < 0:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：{field_name}必须为非负整数（当前值：{text}）"
            )
        return value

    # ------------------------------------------------------------- statistics
    @staticmethod
    def department_code(employee_id: str) -> str:
        """Department code: the first 2 digits of the employee ID."""
        return employee_id[:2]

    def build_summary(self) -> dict:
        self._require_loaded()
        total = len(self._employees)
        counts: dict[str, int] = {}
        for employee in self._employees:
            code = self.department_code(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        departments = [
            {"code": code, "headcount": counts[code], "ratio": counts[code] / total}
            for code in sorted(counts)
        ]
        points = [employee["score"] for employee in self._employees]
        return {
            "total": total,
            "departments": departments,
            "points_max": max(points),
            "points_min": min(points),
            "points_avg": sum(points) / total,
        }

    def format_summary(self) -> str:
        summary = self.build_summary()
        lines = [
            f"Source file: {self.source_file}",
            f"Imported at: {self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {summary['total']}",
            "Department headcount ratios:",
        ]
        for dept in summary["departments"]:
            lines.append(
                f"  Department {dept['code']}: {dept['headcount']} ({dept['ratio']:.2%})"
            )
        lines.append(
            "Participation points - max: {}, min: {}, average: {:.2f}".format(
                summary["points_max"], summary["points_min"], summary["points_avg"]
            )
        )
        return "\n".join(lines)

    # ---------------------------------------------------------- preview/query
    def preview(self, ascending: bool = True) -> list[dict]:
        """Top 10 records sorted by length of employment."""
        self._require_loaded()
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[: self.PREVIEW_SIZE]

    def find_by_id(self, employee_id: str) -> Optional[dict]:
        """Exact match on employee ID; returns None when not found."""
        self._require_loaded()
        target = employee_id.strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None

    @staticmethod
    def format_table(records: list[dict], start_index: int = 1) -> str:
        if not records:
            return "(no records)"
        header = (
            f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}"
            f"{'Points':>8}{'Tenure(m)':>11}"
        )
        lines = [header, "-" * len(header)]
        for index, record in enumerate(records, start=start_index):
            lines.append(
                f"{index:<5}{record['name']:<16}{record['employee_id']:<14}"
                f"{record['employee_id'][:2]:<6}{record['score']:>8}{record['tenure']:>11}"
            )
        return "\n".join(lines)
