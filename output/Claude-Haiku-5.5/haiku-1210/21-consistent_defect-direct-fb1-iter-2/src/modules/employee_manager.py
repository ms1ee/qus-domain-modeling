import re

from utils.file_utils import FileUtils
from utils.stats import mean


class ImportFailure(Exception):
    """Raised when the employee list cannot be imported (message in Chinese)."""


HEADER_NAMES = {"name", "姓名"}
FIELD_SPLIT_PATTERN = re.compile(r"[,\t，]")


class EmployeeManager:
    """Imports, summarizes, previews and queries employee records."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path):
        """Import an employee list from a CSV/text file.

        Each record must contain: name, employee ID, participation points
        (integer), length of employment in months (integer).
        Raises ImportFailure with a Chinese message on any format error.
        """
        try:
            lines = self.file_utils.read_lines(path)
        except (OSError, ValueError) as exc:
            raise ImportFailure(f"错误：无法读取文件（{exc}）。导入已终止。") from exc
        self.employees = self.parse_lines(lines)
        return self.employees

    def parse_lines(self, lines):
        employees = []
        seen_ids = set()
        is_first_content_line = True

        for line_no, raw in enumerate(lines, 1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue

            parts = [part.strip() for part in FIELD_SPLIT_PATTERN.split(line)]

            if is_first_content_line:
                is_first_content_line = False
                if parts[0].lower() in HEADER_NAMES:
                    continue

            if len(parts) != 4:
                raise ImportFailure(
                    f"错误：第 {line_no} 行格式不正确，每行必须包含 4 个字段"
                    f"（姓名、工号、参与积分、在职月数），当前为 {len(parts)} 个字段。导入已终止。"
                )

            name, emp_id, score_text, tenure_text = parts

            if not name:
                raise ImportFailure(f"错误：第 {line_no} 行缺少姓名字段。导入已终止。")
            if not emp_id:
                raise ImportFailure(f"错误：第 {line_no} 行缺少工号字段。导入已终止。")
            if not score_text:
                raise ImportFailure(f"错误：第 {line_no} 行缺少参与积分字段。导入已终止。")
            if not tenure_text:
                raise ImportFailure(f"错误：第 {line_no} 行缺少在职月数字段。导入已终止。")

            if len(emp_id) < 2 or not (emp_id[0].isdigit() and emp_id[1].isdigit()):
                raise ImportFailure(
                    f"错误：第 {line_no} 行工号格式不正确，工号前两位必须为数字（用于解析部门）。导入已终止。"
                )
            if emp_id in seen_ids:
                raise ImportFailure(f"错误：第 {line_no} 行工号 '{emp_id}' 重复。导入已终止。")

            score = self._parse_non_negative_int(score_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "在职月数")

            seen_ids.add(emp_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": emp_id,
                    "score": score,
                    "tenure": tenure,
                    "department": emp_id[:2],
                }
            )

        if not employees:
            raise ImportFailure("错误：文件中没有有效的员工记录。导入已终止。")
        return employees

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_name):
        try:
            value = int(text)
        except ValueError as exc:
            raise ImportFailure(
                f"错误：第 {line_no} 行的{field_name}必须为整数，当前为 '{text}'。导入已终止。"
            ) from exc
        if value < 0:
            raise ImportFailure(f"错误：第 {line_no} 行的{field_name}不能为负数。导入已终止。")
        return value

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def department_counts(self):
        counts = {}
        for emp in self.employees:
            counts[emp["department"]] = counts.get(emp["department"], 0) + 1
        return counts

    def build_summary_lines(self):
        if not self.employees:
            return ["No employee data loaded."]

        total = len(self.employees)
        lines = [f"Total number of people: {total}", "Department headcount ratios:"]
        for dept, count in sorted(self.department_counts().items()):
            lines.append(f"  Department {dept}: {count} ({count / total * 100:.2f}%)")

        scores = [emp["score"] for emp in self.employees]
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {max(scores)}")
        lines.append(f"  Minimum: {min(scores)}")
        lines.append(f"  Average: {mean(scores):.2f}")
        return lines

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview(self, order="desc", limit=10):
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=(order == "desc"))
        return ordered[:limit]

    def find_by_id(self, employee_id):
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None

    @staticmethod
    def format_table(records):
        header = f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':<10}{'Tenure(m)':<10}"
        lines = [header, "-" * len(header)]
        for idx, emp in enumerate(records, 1):
            lines.append(
                f"{idx:<5}{emp['name']:<16}{emp['employee_id']:<14}{emp['department']:<6}"
                f"{emp['score']:<10}{emp['tenure']:<10}"
            )
        if not records:
            lines.append("(no records)")
        return lines
