"""Employee list import, statistics, preview and query."""

import os
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from utils.file_utils import FileUtils


HEADER_KEYWORDS = ("name", "employee", "points", "tenure", "id", "姓名", "工号", "积分", "工龄")


class ImportFormatError(Exception):
    """Raised when the employee file cannot be imported."""


def department_code(employee_id):
    """Department is parsed from the first two characters of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []
        self._source_file_path = None
        self._imported_at = None

    # ----- Properties ----------------------------------------------------

    @property
    def employees(self):
        """Return a copy of the employee records.

        Each record: {"name", "employee_id", "score", "tenure"}.
        """
        return [dict(e) for e in self._employees]

    @property
    def source_file_path(self):
        return self._source_file_path

    @property
    def imported_at(self):
        return self._imported_at

    def has_employees(self):
        return bool(self._employees)

    # ----- Import --------------------------------------------------------

    def import_file(self, path):
        """Import an employee list file. Returns the number of imported records.

        Raises ImportFormatError (with a Chinese message) on any failure;
        the existing list is left unchanged in that case.
        """
        if not os.path.isfile(path):
            raise ImportFormatError(f"文件不存在或无法访问：{path}")
        try:
            text = self._file_utils.read_text(path)
        except (OSError, ValueError) as exc:
            raise ImportFormatError(f"无法读取文件：{exc}") from exc

        employees = self.parse_text(text)
        self._employees = employees
        self._source_file_path = os.path.abspath(path)
        self._imported_at = datetime.now()
        return len(employees)

    @classmethod
    def parse_text(cls, text):
        """Parse CSV/text content into a list of employee dictionaries."""
        employees = []
        first_content_line = True
        for line_no, raw in enumerate(text.splitlines(), start=1):
            line = raw.replace("\ufeff", "").strip()
            if not line:
                continue
            fields = cls._split_fields(line)

            if first_content_line:
                first_content_line = False
                if cls._is_header(fields):
                    continue

            if len(fields) < 4:
                raise ImportFormatError(
                    f"第{line_no}行格式错误：字段缺失，应包含姓名、工号、参与积分、工龄（月）4个字段"
                )
            if len(fields) > 4:
                raise ImportFormatError(
                    f"第{line_no}行格式错误：字段数量过多（应为4个字段，实际{len(fields)}个）"
                )

            name, employee_id, points_text, tenure_text = fields
            if not name or not employee_id or not points_text or not tenure_text:
                raise ImportFormatError(f"第{line_no}行格式错误：存在缺失字段")
            if len(employee_id) < 2:
                raise ImportFormatError(f"第{line_no}行格式错误：工号至少需要2位字符")

            try:
                points = int(points_text)
            except ValueError:
                raise ImportFormatError(f"第{line_no}行格式错误：参与积分必须为整数")
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise ImportFormatError(f"第{line_no}行格式错误：工龄（月）必须为整数")
            if tenure < 0:
                raise ImportFormatError(f"第{line_no}行格式错误：工龄（月）不能为负数")

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise ImportFormatError("文件中没有有效的员工记录")
        return employees

    @staticmethod
    def _split_fields(line):
        line = line.replace("，", ",")
        if "," in line:
            return [part.strip() for part in line.split(",")]
        if "\t" in line:
            return [part.strip() for part in line.split("\t")]
        if ";" in line:
            return [part.strip() for part in line.split(";")]
        return line.split()

    @staticmethod
    def _is_header(fields):
        if len(fields) < 4:
            return False
        joined = " ".join(fields).lower()
        if not any(keyword in joined for keyword in HEADER_KEYWORDS):
            return False
        try:
            int(fields[2])
            int(fields[3])
            return False
        except ValueError:
            return True

    # ----- Statistics ----------------------------------------------------

    def compute_summary(self):
        """Return summary statistics, or None if no employees are loaded."""
        if not self._employees:
            return None
        total = len(self._employees)

        counts = {}
        for employee in self._employees:
            code = department_code(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1

        departments = []
        for code in sorted(counts):
            ratio = (Decimal(counts[code]) / Decimal(total)).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )
            departments.append({"code": code, "headcount": counts[code], "ratio": ratio})

        points = [e["score"] for e in self._employees]
        average = (Decimal(sum(points)) / Decimal(total)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        return {
            "total": total,
            "departments": departments,
            "max_points": max(points),
            "min_points": min(points),
            "average_points": average,
        }

    def format_summary(self):
        summary = self.compute_summary()
        if summary is None:
            return "No employee list loaded."
        lines = [
            "=== Employee List Summary ===",
            f"Source file: {self._source_file_path}",
            f"Imported at: {self._imported_at:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {summary['total']}",
            "Department headcount ratios (by first 2 digits of employee ID):",
        ]
        for dept in summary["departments"]:
            percent = (dept["ratio"] * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            lines.append(
                f"  Dept {dept['code']}: {dept['headcount']} ({percent}%)"
            )
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {summary['max_points']}")
        lines.append(f"  Minimum: {summary['min_points']}")
        lines.append(f"  Average: {summary['average_points']}")
        return "\n".join(lines)

    # ----- Preview and query ---------------------------------------------

    def preview(self, descending=False):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[: self.PREVIEW_SIZE]]

    def find_by_id(self, employee_id):
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
