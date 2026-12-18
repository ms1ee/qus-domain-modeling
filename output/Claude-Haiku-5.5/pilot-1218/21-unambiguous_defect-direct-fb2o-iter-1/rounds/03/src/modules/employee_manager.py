"""Employee list management: import, statistics, preview and query."""

import re

from utils.file_utils import FileUtils

FIELD_SPLIT_PATTERN = re.compile(r"[,\t;，；]")
HEADER_NAME_VALUES = {"name", "姓名"}
HEADER_ID_VALUES = {"employee_id", "employee id", "id", "工号"}


class ImportFormatError(Exception):
    """Raised when the employee file cannot be imported (message in Chinese)."""


def get_department(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Manages the employee list used by the lottery."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []

    def import_file(self, path):
        """Import employees from a CSV/text file.

        Returns the number of imported employees. On any format error an
        ImportFormatError is raised and the current list is left unchanged.
        """
        lines = self.file_utils.read_text_lines(path)
        employees = self.parse_lines(lines)
        self.employees = employees
        return len(employees)

    @staticmethod
    def parse_lines(lines):
        """Parse lines in the form: name,employee_id,points,tenure_months."""
        employees = []
        seen_ids = set()
        first_content_line = True
        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue
            fields = [field.strip() for field in FIELD_SPLIT_PATTERN.split(line)]
            if first_content_line:
                first_content_line = False
                if len(fields) >= 2 and (
                    fields[0].lower() in HEADER_NAME_VALUES
                    or fields[1].lower() in HEADER_ID_VALUES
                ):
                    continue
            if len(fields) < 4:
                raise ImportFormatError(
                    f"第{line_no}行格式错误：缺少字段，每行必须包含姓名、工号、参与积分、工龄四个字段。"
                )
            if len(fields) > 4 or any(field == "" for field in fields):
                raise ImportFormatError(
                    f"第{line_no}行格式错误：字段数量不正确或存在空字段，每行必须包含姓名、工号、参与积分、工龄四个字段。"
                )
            name, employee_id, score_text, tenure_text = fields
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise ImportFormatError(
                    f"第{line_no}行工号格式错误：工号前两位必须为数字（{employee_id}）。"
                )
            try:
                score = int(score_text)
            except ValueError:
                raise ImportFormatError(
                    f"第{line_no}行参与积分必须为整数：{score_text}"
                ) from None
            if score < 0:
                raise ImportFormatError(f"第{line_no}行参与积分必须为非负整数：{score_text}")
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise ImportFormatError(
                    f"第{line_no}行工龄必须为整数（月）：{tenure_text}"
                ) from None
            if tenure < 0:
                raise ImportFormatError(f"第{line_no}行工龄必须为非负整数（月）：{tenure_text}")
            if employee_id in seen_ids:
                raise ImportFormatError(f"第{line_no}行工号重复：{employee_id}")
            seen_ids.add(employee_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": score,
                    "tenure": tenure,
                }
            )
        if not employees:
            raise ImportFormatError("文件中没有有效的员工记录。")
        return employees

    def get_summary(self):
        """Return summary statistics for the current employee list."""
        total = len(self.employees)
        if total == 0:
            return None
        department_counts = {}
        for employee in self.employees:
            department = get_department(employee["employee_id"])
            department_counts[department] = department_counts.get(department, 0) + 1
        department_ratios = {
            dept: count / total for dept, count in sorted(department_counts.items())
        }
        scores = [employee["score"] for employee in self.employees]
        return {
            "total": total,
            "department_counts": dict(sorted(department_counts.items())),
            "department_ratios": department_ratios,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_summary(self):
        """Return a printable summary text."""
        summary = self.get_summary()
        if summary is None:
            return "No employee data loaded."
        lines = [
            "=== Employee List Summary ===",
            f"Total employees: {summary['total']}",
            "Department headcount ratios (first 2 digits of employee ID):",
        ]
        for dept, ratio in summary["department_ratios"].items():
            count = summary["department_counts"][dept]
            lines.append(f"  Department {dept}: {count} ({ratio * 100:.2f}%)")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {summary['score_max']}")
        lines.append(f"  Minimum: {summary['score_min']}")
        lines.append(f"  Average: {summary['score_avg']:.2f}")
        return "\n".join(lines)

    def preview(self, order="asc", limit=10):
        """Return up to `limit` employees sorted by tenure (asc or desc)."""
        descending = order.lower() == "desc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(employee) for employee in ordered[:limit]]

    def query_by_id(self, employee_id):
        """Return the employee with the given ID, or None if not found."""
        for employee in self.employees:
            if employee["employee_id"] == employee_id:
                return dict(employee)
        return None
