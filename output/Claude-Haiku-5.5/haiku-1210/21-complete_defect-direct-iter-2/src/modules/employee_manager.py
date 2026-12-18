"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils

FIELD_NAMES = ("姓名", "工号", "参与积分", "工龄(月)")
SPLIT_PATTERN = re.compile(r"[,\t;，；]")
HEADER_KEYWORDS = ("name", "employee", "score", "tenure", "姓名", "工号", "员工", "积分", "工龄")
HEADER_LINE = f"{'No.':>4}  {'Name':<12}{'Employee ID':<12}{'Dept':<6}{'Points':>8}{'Tenure(m)':>12}"


class EmployeeImportError(ValueError):
    """Raised when the employee list cannot be imported (message in Chinese)."""


def get_department(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


def format_employee_row(index, employee):
    """Format one employee as a fixed-width table row."""
    return (
        f"{index:>4}  {employee['name']:<12}{employee['employee_id']:<12}"
        f"{get_department(employee['employee_id']):<6}"
        f"{employee['score']:>8}{employee['tenure']:>12}"
    )


class EmployeeManager:
    """Manages the loaded employee list."""

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    @property
    def employees(self):
        return [dict(e) for e in self._employees]

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path):
        """Import an employee list from a CSV/TXT file. Returns the loaded employees.

        On any format problem an EmployeeImportError with a Chinese message is raised
        and the previously loaded list is left unchanged.
        """
        try:
            text = self._file_utils.read_text(path)
        except UnicodeDecodeError as exc:
            raise EmployeeImportError(f"文件编码无法识别：{exc}") from exc
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc
        employees = self.parse_text(text)
        self._employees = employees
        return self.employees

    def parse_text(self, text):
        """Parse employee records from text. Each line: name, employee ID, points, tenure."""
        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip().lstrip("\ufeff")
            if not line or line.startswith("#"):
                continue
            fields = [part.strip() for part in SPLIT_PATTERN.split(line)]
            if first_record:
                first_record = False
                if self._looks_like_header(fields):
                    continue
            if len(fields) > len(FIELD_NAMES):
                raise EmployeeImportError(
                    f"第{line_no}行字段数量过多，应包含4个字段（姓名、工号、参与积分、工龄）。"
                )
            missing = [
                FIELD_NAMES[i]
                for i in range(len(FIELD_NAMES))
                if i >= len(fields) or not fields[i]
            ]
            if missing:
                raise EmployeeImportError(f"第{line_no}行缺少字段：{'、'.join(missing)}。")

            name, employee_id, score_text, tenure_text = fields[0], fields[1], fields[2], fields[3]
            if not re.fullmatch(r"\d{2,}", employee_id):
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：'{employee_id}'（工号应为至少两位的数字）。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：'{employee_id}'。")
            score = self._parse_non_negative_int(score_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "工龄(月)", line_no)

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
    def _looks_like_header(fields):
        if len(fields) < 3:
            return False
        joined = " ".join(fields).lower()
        if not any(keyword in joined for keyword in HEADER_KEYWORDS):
            return False
        try:
            int(fields[2])
            return False
        except ValueError:
            return True

    @staticmethod
    def _parse_non_negative_int(text, label, line_no):
        try:
            value = int(text)
        except ValueError as exc:
            raise EmployeeImportError(f"第{line_no}行{label}必须为整数：'{text}'。") from exc
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行{label}不能为负数：'{text}'。")
        return value

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def get_statistics(self):
        total = len(self._employees)
        counts = Counter(get_department(e["employee_id"]) for e in self._employees)
        departments = {
            dept: {"count": count, "ratio": (count / total) if total else 0.0}
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / total) if total else 0.0,
        }

    def format_statistics(self):
        stats = self.get_statistics()
        lines = [
            "=== Employee Summary ===",
            f"Total employees: {stats['total']}",
            "Department headcount ratios:",
        ]
        if not stats["departments"]:
            lines.append("  (no data)")
        for dept, info in stats["departments"].items():
            lines.append(f"  Dept {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {stats['score_max']}")
        lines.append(f"  Minimum: {stats['score_min']}")
        lines.append(f"  Average: {stats['score_avg']:.2f}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview_by_tenure(self, ascending=True, limit=10):
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=not ascending)
        return [dict(e) for e in ordered[:limit]]

    def query_by_id(self, employee_id):
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
