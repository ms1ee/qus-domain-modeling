"""Employee list import, statistics, preview and query."""
import os

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported. The message is in Chinese."""


# Header keywords that may appear in an optional first header row.
HEADER_KEYWORDS = {
    "name", "姓名", "employee_id", "employee id", "id", "工号", "员工编号",
    "score", "points", "积分", "tenure", "tenure_months", "司龄", "工龄", "入职月数",
}
DELIMITERS = (",", "\t", ";")


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_LIMIT = 10

    def __init__(self):
        self.employees = []
        self.file_utils = FileUtils()

    # ----------------------------------------------------------------- import
    def import_file(self, path):
        """Import a CSV/text employee file. Raises EmployeeImportError on failure.

        Expected fields per line: name, employee ID, participation points, length of employment (months).
        Returns the list of imported employee dictionaries.
        """
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"导入失败：文件不存在（{path}）。")
        try:
            text = self.file_utils.read_text(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件（{exc}）。") from exc

        employees = self.parse_text(text)
        self.employees = employees
        return list(employees)

    def parse_text(self, text):
        """Parse raw text content into a list of employee dictionaries."""
        rows = []
        seen_ids = set()
        delimiter = None
        first_data_line = True

        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            if delimiter is None:
                delimiter = self._detect_delimiter(line)
            fields = self._split_line(line, delimiter)

            if first_data_line:
                first_data_line = False
                if self._is_header(fields):
                    continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行格式错误，应包含4个字段"
                    f"（姓名、工号、积分、司龄），实际为{len(fields)}个字段。")

            name, emp_id, score_text, tenure_text = fields
            labeled = (("姓名", name), ("工号", emp_id), ("积分", score_text), ("司龄", tenure_text))
            missing = [label for label, value in labeled if not value]
            if missing:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行缺少字段：{'、'.join(missing)}。")

            if len(emp_id) < 2 or not (emp_id[:2].isascii() and emp_id[:2].isdigit()):
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行工号格式错误，工号前两位必须为数字（用于识别部门）。")

            if emp_id in seen_ids:
                raise EmployeeImportError(f"导入失败：第{line_no}行工号 {emp_id} 重复。")

            score = self._parse_int(score_text, "积分", line_no)
            tenure = self._parse_int(tenure_text, "司龄", line_no)
            if score < 0:
                raise EmployeeImportError(f"导入失败：第{line_no}行积分必须为非负整数。")
            if tenure < 0:
                raise EmployeeImportError(f"导入失败：第{line_no}行司龄必须为非负整数（月）。")

            seen_ids.add(emp_id)
            rows.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })

        if not rows:
            raise EmployeeImportError("导入失败：文件中没有有效的员工数据。")
        return rows

    @staticmethod
    def _detect_delimiter(line):
        for delimiter in DELIMITERS:
            if delimiter in line:
                return delimiter
        return None

    @staticmethod
    def _split_line(line, delimiter):
        if delimiter is None:
            return line.split()
        return [field.strip() for field in line.split(delimiter)]

    @staticmethod
    def _is_header(fields):
        return any(field.strip().lower() in HEADER_KEYWORDS for field in fields)

    @staticmethod
    def _parse_int(value, label, line_no):
        try:
            return int(value)
        except ValueError:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行的{label}必须为整数（当前值：{value}）。") from None

    # ------------------------------------------------------------- utilities
    @staticmethod
    def get_department(employee_id):
        """Department code parsed from the first two digits of the employee ID."""
        return employee_id[:2]

    def get_statistics(self):
        """Return summary statistics for the current employee list."""
        total = len(self.employees)
        if total == 0:
            return {"total": 0, "departments": {}, "score_max": None,
                    "score_min": None, "score_avg": None}

        dept_counts = {}
        for employee in self.employees:
            dept = self.get_department(employee["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1

        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": {
                dept: {"count": count, "ratio": count / total}
                for dept, count in sorted(dept_counts.items())
            },
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self):
        """Human-readable statistics text."""
        stats = self.get_statistics()
        if stats["total"] == 0:
            return "No employee data available."
        lines = [
            "=" * 60,
            "Employee List Statistics",
            "=" * 60,
            f"Total number of employees: {stats['total']}",
            "",
            "Department headcount ratios (department = first 2 digits of employee ID):",
        ]
        for dept, info in stats["departments"].items():
            lines.append(f"  Dept {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        lines.extend([
            "",
            "Participation points distribution:",
            f"  Maximum: {stats['score_max']}",
            f"  Minimum: {stats['score_min']}",
            f"  Average: {stats['score_avg']:.2f}",
        ])
        return "\n".join(lines)

    def preview_by_tenure(self, ascending=True, limit=None):
        """Top records sorted by length of employment."""
        if limit is None:
            limit = self.PREVIEW_LIMIT
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        return [dict(e) for e in ordered[:limit]]

    def find_by_id(self, employee_id):
        """Precise lookup by employee ID. Returns the employee dict or None."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
