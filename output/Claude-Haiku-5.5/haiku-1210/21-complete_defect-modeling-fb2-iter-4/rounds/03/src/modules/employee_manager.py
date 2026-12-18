"""Employee list management: import, validation, statistics, preview and query."""

import re
import statistics
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


_INT_PATTERN = re.compile(r"^\d+$")
_FIELD_LABELS = ["姓名", "工号", "参与积分", "工龄（月）"]


class EmployeeImportError(Exception):
    """Raised when the employee file is missing fields or is malformed."""


def get_department(employee_id: str) -> str:
    """Department code is the first 2 digits of the employee ID."""
    return employee_id[:2]


def _is_int_text(text: str) -> bool:
    return bool(_INT_PATTERN.match(text))


def _split_fields(line: str) -> list[str]:
    if "," in line:
        parts = line.split(",")
    elif "\t" in line:
        parts = line.split("\t")
    elif ";" in line:
        parts = line.split(";")
    else:
        parts = line.split()
    return [part.strip() for part in parts]


class EmployeeManager:
    """Holds the imported employee list and provides analysis helpers."""

    def __init__(self, file_utils: FileUtils | None = None) -> None:
        self.file_utils = file_utils or FileUtils()
        self.employees: list[dict] = []
        self.source_file: str | None = None
        self.imported_at: datetime | None = None

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> int:
        """Import employees from a CSV/text file. Returns the number imported."""
        lines = self.file_utils.read_lines(path)
        employees = self.parse_lines(lines)
        if not employees:
            raise EmployeeImportError("文件中没有有效的员工数据。")
        self.employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(employees)

    def parse_lines(self, lines: list[str]) -> list[dict]:
        """Parse and validate raw lines. Raises EmployeeImportError on any problem."""
        records: list[dict] = []
        seen_ids: set[str] = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff")
            if not line or line.startswith("#"):
                continue

            fields = _split_fields(line)

            if first_data_line:
                first_data_line = False
                # Optional header row: the numeric columns are not numbers.
                if len(fields) >= 4 and not _is_int_text(fields[2]) and not _is_int_text(fields[3]):
                    continue

            if len(fields) < 4:
                missing = _FIELD_LABELS[len(fields):]
                raise EmployeeImportError(
                    f"第{line_no}行数据缺少字段：{'、'.join(missing)}。"
                    "文件格式应为：姓名,工号,参与积分,工龄（月）"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式不正确：字段数量超过 4 个。"
                    "文件格式应为：姓名,工号,参与积分,工龄（月）"
                )

            for label, value in zip(_FIELD_LABELS, fields):
                if value == "":
                    raise EmployeeImportError(f"第{line_no}行缺少字段：{label}。")

            name, employee_id, points_text, tenure_text = fields

            if len(employee_id) < 2:
                raise EmployeeImportError(f"第{line_no}行工号格式不正确：至少需要 2 位字符。")
            if not _is_int_text(points_text):
                raise EmployeeImportError(f"第{line_no}行参与积分格式不正确：必须为非负整数。")
            if not _is_int_text(tenure_text):
                raise EmployeeImportError(f"第{line_no}行工龄格式不正确：必须为非负整数（月）。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{employee_id}。")

            seen_ids.add(employee_id)
            records.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": int(points_text),
                    "tenure": int(tenure_text),
                }
            )

        return records

    # ------------------------------------------------------------- statistics
    def summary(self) -> dict:
        """Return summary statistics for the imported employees."""
        total = len(self.employees)
        if total == 0:
            return {"total": 0, "departments": [], "points": None}

        counts = Counter(get_department(e["employee_id"]) for e in self.employees)
        departments = [
            (code, counts[code], counts[code] / total) for code in sorted(counts)
        ]
        scores = [e["score"] for e in self.employees]
        points = {
            "max": max(scores),
            "min": min(scores),
            "avg": statistics.fmean(scores),
        }
        return {"total": total, "departments": departments, "points": points}

    def summary_text(self) -> str:
        """Human-readable summary of the imported list."""
        info = self.summary()
        if info["total"] == 0:
            return "No employee list has been imported."
        lines = [
            "=== Employee List Summary ===",
            f"Source file : {self.source_file}",
            f"Imported at : {self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"Total people: {info['total']}",
            "Department headcount ratios:",
        ]
        for code, count, ratio in info["departments"]:
            lines.append(f"  Dept {code}: {count} ({ratio * 100:.2f}%)")
        pts = info["points"]
        lines.append("Participation points distribution:")
        lines.append(f"  Max: {pts['max']}")
        lines.append(f"  Min: {pts['min']}")
        lines.append(f"  Avg: {pts['avg']:.2f}")
        return "\n".join(lines)

    # ---------------------------------------------------------- preview/query
    def preview(self, ascending: bool = False, limit: int = 10) -> list[dict]:
        """Top records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[:limit]

    def find_by_id(self, employee_id: str) -> dict | None:
        """Precise query by employee ID."""
        for employee in self.employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None
