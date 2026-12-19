"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported; the message is in Chinese."""


class EmployeeManager:
    """Manages the employee list used by the lottery."""

    PREVIEW_SIZE = 10
    FIELD_SPLIT_PATTERN = re.compile(r"[,\t;，；]")
    INT_PATTERN = re.compile(r"[+-]?\d+")
    ID_PATTERN = re.compile(r"[0-9A-Za-z]{2,}")
    HEADER_NAMES = {"name", "姓名"}
    MISSING_FIELD_MESSAGE = "第{line}行缺少字段：每行必须包含姓名、工号、参与积分、在职月数"

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    def import_file(self, path):
        """Import employees from a CSV/text file. Returns the number of imported employees."""
        if not self._file_utils.exists(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, UnicodeDecodeError):
            raise EmployeeImportError("文件读取失败，请确认文件存在且编码为UTF-8")
        employees = self.parse_lines(lines)
        self.employees = employees
        return len(employees)

    def parse_lines(self, lines):
        """Parse text lines into employee dicts. Raises EmployeeImportError on any problem."""
        employees = []
        seen_ids = set()
        first_content_line = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = [f.strip() for f in self.FIELD_SPLIT_PATTERN.split(line)]

            if first_content_line:
                first_content_line = False
                if (
                    len(fields) >= 3
                    and fields[0].lower() in self.HEADER_NAMES
                    and not self.INT_PATTERN.fullmatch(fields[2])
                ):
                    continue  # optional header row

            if len(fields) < 4 or any(f == "" for f in fields[:4]):
                raise EmployeeImportError(self.MISSING_FIELD_MESSAGE.format(line=line_no))
            if len(fields) > 4:
                raise EmployeeImportError(f"第{line_no}行格式错误：字段数量超出要求（应为4个字段）")

            name, employee_id, score_text, tenure_text = fields
            if not self.ID_PATTERN.fullmatch(employee_id):
                raise EmployeeImportError(f"第{line_no}行格式错误：工号必须为至少2位的字母或数字")
            if not self.INT_PATTERN.fullmatch(score_text) or int(score_text) < 0:
                raise EmployeeImportError(f"第{line_no}行格式错误：参与积分必须为非负整数")
            if not self.INT_PATTERN.fullmatch(tenure_text) or int(tenure_text) < 0:
                raise EmployeeImportError(f"第{line_no}行格式错误：在职月数必须为非负整数")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行错误：工号 {employee_id} 重复")

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": int(score_text),
                "tenure": int(tenure_text),
            })
        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录")
        return employees

    @staticmethod
    def department_of(employee):
        """Department code is the first 2 digits of the employee ID."""
        return str(employee["employee_id"])[:2]

    def get_summary(self):
        """Return summary statistics as a dict, or None if there are no employees."""
        if not self.employees:
            return None
        total = len(self.employees)
        dept_counts = Counter(self.department_of(e) for e in self.employees)
        dept_counts_sorted = dict(sorted(dept_counts.items()))
        dept_ratios = {d: c / total for d, c in dept_counts_sorted.items()}
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "department_counts": dept_counts_sorted,
            "department_ratios": dept_ratios,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_summary(self):
        """Print the summary statistics of the imported list."""
        summary = self.get_summary()
        if summary is None:
            print("暂无员工数据，请先导入名单。")
            return
        print("\n=== 员工名单统计 ===")
        print(f"总人数: {summary['total']}")
        print("部门人数占比:")
        for dept, count in summary["department_counts"].items():
            ratio = summary["department_ratios"][dept] * 100
            print(f"  部门 {dept}: {count} 人 ({ratio:.2f}%)")
        print("参与积分分布:")
        print(f"  最大值: {summary['score_max']}")
        print(f"  最小值: {summary['score_min']}")
        print(f"  平均值: {summary['score_avg']:.2f}")

    def preview(self, order="asc"):
        """Return the top 10 records sorted by length of employment."""
        reverse = order == "desc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)
        return ordered[:self.PREVIEW_SIZE]

    def print_preview(self, order="asc"):
        """Print the top 10 records sorted by length of employment."""
        if not self.employees:
            print("暂无员工数据，请先导入名单。")
            return
        label = "降序" if order == "desc" else "升序"
        print(f"\n=== 在职月数排序预览（{label}，前{self.PREVIEW_SIZE}条）===")
        for index, emp in enumerate(self.preview(order), start=1):
            print(
                f"{index}. {emp['name']} | 工号: {emp['employee_id']} | "
                f"积分: {emp['score']} | 在职月数: {emp['tenure']}"
            )

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None
