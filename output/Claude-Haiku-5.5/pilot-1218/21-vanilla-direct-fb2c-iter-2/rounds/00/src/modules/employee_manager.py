"""Employee list management: import, statistics, preview and query."""
import re
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee file cannot be imported."""


DELIMITER_PATTERN = re.compile(r"\s*[,，;\t]\s*")
INTEGER_PATTERN = re.compile(r"^\d+$")
HEADER_NAMES = {"name", "姓名"}
PREVIEW_SIZE = 10


class EmployeeManager:
    """Manages the employee list loaded from CSV/text files."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self.employees = []

    def import_file(self, path):
        """Import employees from file. Returns the number of imported employees.

        Raises EmployeeImportError (with a Chinese message) on any failure.
        """
        path = (path or "").strip().strip('"').strip("'")
        if not path or not self._file_utils.file_exists(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            lines = self._file_utils.read_lines(path)
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc
        self.employees = self.parse_lines(lines)
        return len(self.employees)

    def parse_lines(self, lines):
        """Parse raw lines into employee dictionaries."""
        employees = []
        seen_ids = set()
        header_allowed = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split(line)

            if header_allowed:
                header_allowed = False
                if fields and fields[0].lower() in HEADER_NAMES:
                    continue

            if len(fields) < 4 or any(field == "" for field in fields[:4]):
                raise EmployeeImportError(
                    f"第{line_no}行数据不完整：每行必须包含姓名、工号、参与积分、工龄（月）四个字段。"
                )

            name, employee_id, score_text, tenure_text = fields[:4]

            if not employee_id.isdigit() or len(employee_id) < 2:
                raise EmployeeImportError(
                    f"第{line_no}行工号格式不正确：工号必须为数字且至少两位。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{employee_id}")

            score = self._parse_non_negative_int(score_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄（月）")

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工数据。")
        return employees

    @staticmethod
    def _split(line):
        if DELIMITER_PATTERN.search(line):
            return [field.strip() for field in DELIMITER_PATTERN.split(line)]
        return line.split()

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_name):
        if not INTEGER_PATTERN.match(text):
            raise EmployeeImportError(
                f"第{line_no}行{field_name}格式不正确：必须为非负整数，实际为“{text}”。"
            )
        return int(text)

    @staticmethod
    def department_of(employee):
        """Department is derived from the first 2 digits of the employee ID."""
        return str(employee["employee_id"])[:2]

    def get_statistics(self):
        """Return summary statistics of the current employee list."""
        total = len(self.employees)
        if total == 0:
            return None
        counts = Counter(self.department_of(e) for e in self.employees)
        departments = [
            (dept, counts[dept], counts[dept] / total)
            for dept in sorted(counts)
        ]
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self):
        """Return statistics as a list of printable lines."""
        stats = self.get_statistics()
        if stats is None:
            return ["No employee data loaded."]
        lines = [
            f"Total employees: {stats['total']}",
            "Department headcount ratios:",
        ]
        for dept, count, ratio in stats["departments"]:
            lines.append(f"  Dept {dept}: {count} ({ratio:.2%})")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {stats['score_max']}")
        lines.append(f"  Minimum: {stats['score_min']}")
        lines.append(f"  Average: {stats['score_avg']:.2f}")
        return lines

    def preview(self, descending=True):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:PREVIEW_SIZE]

    def query(self, employee_id):
        """Return the employee with the given ID, or None if not found."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
