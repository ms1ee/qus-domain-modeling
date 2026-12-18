"""Employee list import, statistics, preview and query."""
import os
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from utils.file_utils import FileUtils

_FIELD_SEPARATOR = re.compile(r"\s*[,，;；\t]\s*")
_HEADER_KEYWORDS = ("name", "id", "point", "tenure", "month", "employee", "姓名", "工号", "积分", "月")
PREVIEW_LIMIT = 10


class EmployeeImportError(ValueError):
    """Raised when the employee list cannot be imported."""


@dataclass
class EmployeeListStatistics:
    total_people: int
    max_points: int
    min_points: int
    average_points: Decimal


def _split_fields(line):
    stripped = line.strip()
    if _FIELD_SEPARATOR.search(stripped):
        return [part.strip() for part in _FIELD_SEPARATOR.split(stripped)]
    return stripped.split()


def _is_int(text):
    try:
        int(text)
    except ValueError:
        return False
    return True


def _is_header(fields):
    if len(fields) != 4 or _is_int(fields[2]):
        return False
    joined = " ".join(fields).lower()
    return any(keyword in joined for keyword in _HEADER_KEYWORDS)


def _parse_non_negative_int(text, label, line_no):
    try:
        value = int(text)
    except ValueError:
        raise EmployeeImportError(f"导入失败：第{line_no}行{label}必须为整数，实际值为“{text}”。")
    if value < 0:
        raise EmployeeImportError(f"导入失败：第{line_no}行{label}必须为非负整数，实际值为“{text}”。")
    return value


class EmployeeList:
    """Holds the imported employee records."""

    def __init__(self):
        self.source_file = None
        self.imported_at = None
        self.records = []

    @property
    def total_count(self):
        return len(self.records)

    def import_file(self, path):
        """Import a CSV/text file. Returns the number of imported records."""
        text = FileUtils().read_text(path)
        records = self.parse_text(text)
        self.records = records
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(records)

    @staticmethod
    def parse_text(text):
        """Parse CSV/text content into employee dictionaries."""
        records = []
        seen_ids = set()
        first_data_line = True
        for line_no, raw in enumerate(text.splitlines(), start=1):
            if not raw.strip():
                continue
            fields = _split_fields(raw)
            if first_data_line:
                first_data_line = False
                if _is_header(fields):
                    continue
            if len(fields) != 4:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行格式错误，应包含4个字段"
                    f"（姓名、工号、参与积分、在职月数），实际为{len(fields)}个字段。"
                )
            name, employee_id, points_text, tenure_text = fields
            missing = [
                label
                for label, value in (
                    ("姓名", name),
                    ("工号", employee_id),
                    ("参与积分", points_text),
                    ("在职月数", tenure_text),
                )
                if not value
            ]
            if missing:
                raise EmployeeImportError(f"导入失败：第{line_no}行缺少字段：{'、'.join(missing)}。")
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行工号“{employee_id}”格式不正确，前两位应为数字（用于解析部门）。"
                )
            points = _parse_non_negative_int(points_text, "参与积分", line_no)
            tenure = _parse_non_negative_int(tenure_text, "在职月数", line_no)
            if employee_id in seen_ids:
                raise EmployeeImportError(f"导入失败：第{line_no}行工号“{employee_id}”重复。")
            seen_ids.add(employee_id)
            records.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": points,
                    "tenure": tenure,
                }
            )
        if not records:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。")
        return records

    def statistics(self):
        if not self.records:
            raise ValueError("员工名单为空，无法统计。")
        total = len(self.records)
        points = [record["score"] for record in self.records]
        average = (Decimal(sum(points)) / Decimal(total)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return EmployeeListStatistics(
            total_people=total,
            max_points=max(points),
            min_points=min(points),
            average_points=average,
        )

    def department_distribution(self):
        """Return list of (department code, headcount, percentage Decimal), sorted by code."""
        total = len(self.records)
        counts = {}
        for record in self.records:
            code = record["employee_id"][:2]
            counts[code] = counts.get(code, 0) + 1
        distribution = []
        for code in sorted(counts):
            ratio = (Decimal(counts[code]) * 100 / Decimal(total)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            distribution.append((code, counts[code], ratio))
        return distribution

    def format_statistics(self):
        stats = self.statistics()
        lines = [
            "========== Employee List Statistics ==========",
            f"总人数: {stats.total_people}",
            f"参与积分 最大值: {stats.max_points} | 最小值: {stats.min_points} | 平均值: {stats.average_points}",
            "部门人数占比（按工号前两位）:",
        ]
        for code, count, ratio in self.department_distribution():
            lines.append(f"  部门 {code}: {count} 人 ({ratio}%)")
        return "\n".join(lines)

    def preview(self, ascending=True, limit=PREVIEW_LIMIT):
        """Return up to `limit` records sorted by length of employment."""
        ordered = sorted(self.records, key=lambda r: (r["tenure"], r["name"]), reverse=not ascending)
        return [dict(record) for record in ordered[:limit]]

    def query_by_id(self, employee_id):
        target = str(employee_id).strip()
        for record in self.records:
            if record["employee_id"] == target:
                return dict(record)
        return None
