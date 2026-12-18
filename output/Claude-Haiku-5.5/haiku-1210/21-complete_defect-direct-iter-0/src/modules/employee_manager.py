import re

from utils.file_utils import FileUtils
from utils.stats import department_of, mean


class ImportFormatError(Exception):
    """Raised when an employee list cannot be imported."""


def _is_int(text):
    try:
        int(text)
        return True
    except (TypeError, ValueError):
        return False


class EmployeeManager:
    """Imports and manages the employee list."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.file_utils = FileUtils()
        self.employees = []

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import employees from a CSV/text file.

        The file must contain name, employee ID, participation points (integer)
        and length of employment in months (integer) for each record.
        On any error ImportFormatError is raised and the current list is kept.
        Returns the number of imported records.
        """
        try:
            lines = self.file_utils.read_lines(path)
        except OSError as exc:
            raise ImportFormatError(f"无法读取文件：{exc}") from exc
        employees = self.parse_lines(lines)
        self.employees = employees
        return len(employees)

    @staticmethod
    def _split(line):
        if any(sep in line for sep in (",", ";", "\t")):
            return [part.strip() for part in re.split(r"[,;\t]", line)]
        return line.split()

    def parse_lines(self, lines):
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            parts = self._split(line)

            if first_record:
                first_record = False
                # Optional header line such as "name,employee_id,score,tenure"
                if len(parts) >= 4 and not _is_int(parts[2]) and not _is_int(parts[3]):
                    continue

            if len(parts) < 4:
                raise ImportFormatError(
                    f"第 {line_no} 行字段缺失：应包含姓名、工号、参与积分、工龄(月)四个字段，"
                    f"实际只有 {len(parts)} 个字段。导入已终止。"
                )
            if len(parts) > 4:
                raise ImportFormatError(
                    f"第 {line_no} 行格式错误：字段数量超过四个。导入已终止。"
                )

            name, emp_id, score_text, tenure_text = parts

            if not all((name, emp_id, score_text, tenure_text)):
                raise ImportFormatError(
                    f"第 {line_no} 行字段缺失：姓名、工号、参与积分、工龄均不能为空。导入已终止。"
                )
            if not emp_id.isdigit() or len(emp_id) < 2:
                raise ImportFormatError(
                    f"第 {line_no} 行工号格式错误：工号必须为数字且至少两位。导入已终止。"
                )
            if emp_id in seen_ids:
                raise ImportFormatError(
                    f"第 {line_no} 行工号重复：{emp_id}。导入已终止。"
                )
            if not _is_int(score_text) or int(score_text) < 0:
                raise ImportFormatError(
                    f"第 {line_no} 行参与积分格式错误：应为非负整数。导入已终止。"
                )
            if not _is_int(tenure_text) or int(tenure_text) < 0:
                raise ImportFormatError(
                    f"第 {line_no} 行工龄格式错误：应为非负整数(月)。导入已终止。"
                )

            seen_ids.add(emp_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": emp_id,
                    "score": int(score_text),
                    "tenure": int(tenure_text),
                }
            )

        if not employees:
            raise ImportFormatError("文件中没有有效的员工数据。导入已终止。")
        return employees

    # ------------------------------------------------------------------ queries
    def summary(self):
        """Return summary statistics, or None if no employees are loaded."""
        emps = self.employees
        if not emps:
            return None
        total = len(emps)
        counts = {}
        for emp in emps:
            dept = department_of(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        departments = [
            (dept, count, count / total) for dept, count in sorted(counts.items())
        ]
        scores = [emp["score"] for emp in emps]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": mean(scores),
        }

    def preview(self, descending=False):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None
