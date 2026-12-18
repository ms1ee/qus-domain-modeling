"""Employee list import, statistics, preview and query."""
import os
import re
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported (message is in Chinese)."""


def get_department_code(employee_id):
    """Department is parsed from the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10
    HEADER_NAMES = ("name", "姓名")
    _INT_PATTERN = re.compile(r"^\d+$")

    def __init__(self):
        self.employees = []
        self.source_file = None
        self.imported_at = None
        self._file_utils = FileUtils()

    # ----- Import -----

    def import_file(self, path):
        """Import a CSV/TXT employee file. Returns the number of imported records."""
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            content = self._file_utils.read_text_file(path)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc
        employees = self.parse_content(content)
        self.employees = employees
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return len(employees)

    def parse_content(self, content):
        """Parse raw text content into employee records. Raises EmployeeImportError on error."""
        records = []
        seen_ids = set()
        first_line = True
        for line_no, raw in enumerate(content.splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)
            if first_line:
                first_line = False
                if fields and fields[0].strip().lower() in self.HEADER_NAMES:
                    continue
            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：缺少字段，需要包含姓名、工号、参与积分、在职月数四项。")
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段数量过多，应为4个字段（姓名、工号、参与积分、在职月数）。")
            name, employee_id, points_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{line_no}行错误：姓名为空。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行错误：工号为空。")
            if len(employee_id) < 2:
                raise EmployeeImportError(f"第{line_no}行错误：工号格式不正确（至少2位）。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行错误：工号 {employee_id} 重复。")
            score = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "在职月数")
            seen_ids.add(employee_id)
            records.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
                "department": get_department_code(employee_id),
            })
        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return records

    @staticmethod
    def _split_fields(line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [p.strip() for p in parts]

    def _parse_non_negative_int(self, text, line_no, field_name):
        if not self._INT_PATTERN.match(text or ""):
            raise EmployeeImportError(f"第{line_no}行错误：{field_name}必须为非负整数，实际为“{text}”。")
        return int(text)

    # ----- Statistics -----

    def get_statistics(self):
        total = len(self.employees)
        if total == 0:
            return {"total": 0, "departments": [], "max_points": None,
                    "min_points": None, "avg_points": None}
        counts = {}
        for e in self.employees:
            code = get_department_code(e["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        departments = [
            {"code": code, "headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        ]
        points = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(points),
            "min_points": min(points),
            "avg_points": sum(points) / total,
        }

    def format_statistics(self):
        stats = self.get_statistics()
        if stats["total"] == 0:
            return "No employee data loaded."
        lines = []
        if self.source_file:
            lines.append(f"Source file: {self.source_file}")
        if self.imported_at:
            lines.append(f"Imported at: {self.imported_at.strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"Total employees: {stats['total']}")
        lines.append("Department headcount ratios (by first 2 digits of employee ID):")
        for d in stats["departments"]:
            lines.append(f"  {d['code']}: {d['headcount']} ({d['ratio'] * 100:.2f}%)")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {stats['max_points']}")
        lines.append(f"  Minimum: {stats['min_points']}")
        lines.append(f"  Average: {stats['avg_points']:.2f}")
        return "\n".join(lines)

    # ----- Preview and query -----

    def preview(self, order="desc"):
        """Top 10 records sorted by length of employment ('asc' or 'desc')."""
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ordered[:self.PREVIEW_SIZE]

    def query_by_id(self, employee_id):
        """Precise lookup by employee ID. Returns the record or None."""
        target = (employee_id or "").strip()
        for e in self.employees:
            if e["employee_id"] == target:
                return e
        return None
