"""Employee list management: import, statistics, preview and query."""
import re
from collections import Counter

from utils.file_utils import FileUtils

HEADER_KEYWORDS = {
    "name", "姓名", "employee_id", "employee id", "工号", "员工编号", "id",
    "score", "points", "积分", "tenure", "工龄", "司龄", "employment",
}
PREVIEW_SIZE = 10


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported (message is in Chinese)."""


def get_department(employee_id):
    """Department code: the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Loads and manages the employee list."""

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def load_from_file(self, path):
        """Import the employee list from a CSV/text file.

        Raises EmployeeImportError with a Chinese message when the import fails.
        """
        try:
            text = self._file_utils.read_text(path)
        except FileNotFoundError:
            raise EmployeeImportError("错误：文件不存在（{}），导入已终止。".format(path))
        except (OSError, ValueError) as exc:
            raise EmployeeImportError("错误：无法读取文件（{}），导入已终止。".format(exc))
        self.employees = self.parse_text(text)
        return self.employees

    def parse_text(self, text):
        """Parse employee records from text. Each row: name, ID, points, tenure."""
        employees = []
        seen_ids = set()
        first_row = True
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip().lstrip("\ufeff").strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_row:
                first_row = False
                if self._is_header(fields):
                    continue
            while len(fields) > 4 and fields[-1] == "":
                fields.pop()
            if len(fields) < 4:
                raise EmployeeImportError(
                    "错误：第 {} 行缺少必填字段（需要：姓名、工号、参与积分、工龄），导入已终止。".format(line_no)
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    "错误：第 {} 行格式不正确（字段数超过 4 个），导入已终止。".format(line_no)
                )
            name, emp_id, score_text, tenure_text = fields
            if not name or not emp_id or not score_text or not tenure_text:
                raise EmployeeImportError(
                    "错误：第 {} 行存在空字段（需要：姓名、工号、参与积分、工龄），导入已终止。".format(line_no)
                )
            if not re.fullmatch(r"\d{2}[0-9A-Za-z]*", emp_id):
                raise EmployeeImportError(
                    "错误：第 {} 行工号格式不正确（工号前两位应为数字部门代码），导入已终止。".format(line_no)
                )
            if emp_id in seen_ids:
                raise EmployeeImportError(
                    "错误：第 {} 行工号 {} 重复，导入已终止。".format(line_no, emp_id)
                )
            if not re.fullmatch(r"\d+", score_text):
                raise EmployeeImportError(
                    "错误：第 {} 行参与积分必须为非负整数，导入已终止。".format(line_no)
                )
            if not re.fullmatch(r"\d+", tenure_text):
                raise EmployeeImportError(
                    "错误：第 {} 行工龄必须为非负整数（月），导入已终止。".format(line_no)
                )
            seen_ids.add(emp_id)
            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": int(score_text),
                "tenure": int(tenure_text),
            })
        if not employees:
            raise EmployeeImportError("错误：文件中没有有效的员工记录，导入已终止。")
        return employees

    @staticmethod
    def _split_fields(line):
        for delimiter in (",", "，", "\t", ";"):
            if delimiter in line:
                return [part.strip() for part in line.split(delimiter)]
        return line.split()

    @staticmethod
    def _is_header(fields):
        if not fields:
            return False
        if fields[0].lower() in HEADER_KEYWORDS:
            return True
        return len(fields) > 1 and fields[1].lower() in HEADER_KEYWORDS

    # -------------------------------------------------------------- statistics
    def build_summary(self):
        """Summary statistics text: headcount, department ratios, points distribution."""
        total = len(self.employees)
        if total == 0:
            return "暂无员工数据。"
        dept_counts = Counter(get_department(e["employee_id"]) for e in self.employees)
        scores = [e["score"] for e in self.employees]
        lines = [
            "=== 员工名单统计摘要 ===",
            "员工总人数：{}".format(total),
            "部门人数占比（工号前两位）：",
        ]
        for dept in sorted(dept_counts):
            count = dept_counts[dept]
            lines.append("  部门 {}：{} 人，占比 {:.2f}%".format(dept, count, count / total * 100))
        lines.append("参与积分分布：")
        lines.append("  最大值：{}".format(max(scores)))
        lines.append("  最小值：{}".format(min(scores)))
        lines.append("  平均值：{:.2f}".format(sum(scores) / total))
        return "\n".join(lines)

    # ----------------------------------------------------------- preview/query
    def preview_by_tenure(self, descending=True):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Exact employee query by ID; returns the record or None."""
        employee_id = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None

    @staticmethod
    def format_records(records):
        """Format employee records as a text table."""
        if not records:
            return "  （无记录）"
        lines = ["{:<5}{:<12}{:<14}{:<6}{:<8}{:<10}".format(
            "序号", "姓名", "工号", "部门", "积分", "工龄(月)")]
        for index, employee in enumerate(records, start=1):
            lines.append("{:<5}{:<12}{:<14}{:<6}{:<8}{:<10}".format(
                index,
                employee["name"],
                employee["employee_id"],
                get_department(employee["employee_id"]),
                employee["score"],
                employee["tenure"],
            ))
        return "\n".join(lines)
