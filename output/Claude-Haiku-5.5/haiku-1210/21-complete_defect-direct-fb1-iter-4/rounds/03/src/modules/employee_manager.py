"""Employee list management: import, validation, statistics, preview and query."""

import os
import re

from utils.file_utils import FileUtils
from utils.formatting import format_table

INT_PATTERN = re.compile(r"^[+-]?\d+$")
HEADER_NAMES = ("name", "姓名")


def _is_int(text):
    return bool(INT_PATTERN.match(text))


class EmployeeManager:
    """Manages the employee list imported from CSV or text files."""

    def __init__(self):
        self.employees = []
        self.file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import an employee list file.

        Expected fields per line: name, employee ID, participation points (int),
        length of employment in months (int). Separators: comma, tab or spaces.
        Raises ValueError with a Chinese message on any error; the current list
        is left unchanged in that case.
        """
        path = os.path.abspath(os.path.expanduser(str(path).strip()))
        if not os.path.isfile(path):
            raise ValueError(f"文件不存在：{path}")
        lines = self.file_utils.read_lines(path)
        employees = self.parse_lines(lines)
        self.employees = employees
        return employees

    def parse_lines(self, lines):
        """Parse raw text lines into a list of employee dictionaries."""
        employees = []
        seen_ids = set()
        first_data_line = True

        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue

            fields = [field.strip() for field in self._split_fields(line)]

            if first_data_line:
                first_data_line = False
                if fields and fields[0].lower() in HEADER_NAMES:
                    continue  # header row

            if len(fields) < 4 or any(field == "" for field in fields[:4]):
                raise ValueError(
                    f"第{lineno}行数据缺失：每行必须包含姓名、员工编号、参与积分、工龄月数四个字段。"
                )

            name, emp_id, score_text, tenure_text = fields[:4]

            if len(emp_id) < 2 or not emp_id[:2].isdigit():
                raise ValueError(
                    f"第{lineno}行格式错误：员工编号至少两位，且前两位须为数字（部门代码）。"
                )
            if not _is_int(score_text):
                raise ValueError(
                    f"第{lineno}行格式错误：参与积分必须为整数（当前值：{score_text}）。"
                )
            if not _is_int(tenure_text):
                raise ValueError(
                    f"第{lineno}行格式错误：工龄月数必须为整数（当前值：{tenure_text}）。"
                )

            score = int(score_text)
            tenure = int(tenure_text)
            if score < 0 or tenure < 0:
                raise ValueError(f"第{lineno}行数据错误：参与积分和工龄月数不能为负数。")
            if emp_id in seen_ids:
                raise ValueError(f"第{lineno}行数据错误：员工编号 {emp_id} 重复。")

            seen_ids.add(emp_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": emp_id,
                    "score": score,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise ValueError("文件中没有有效的员工数据。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            return line.split(",")
        if "\t" in line:
            return line.split("\t")
        return line.split()

    # -------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee_id):
        """Department code is the first two digits of the employee ID."""
        return employee_id[:2]

    def get_statistics(self, employees=None):
        """Return summary statistics for the given (or loaded) employees."""
        emps = self.employees if employees is None else employees
        total = len(emps)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": None,
                "score_min": None,
                "score_avg": None,
            }

        counts = {}
        for emp in emps:
            dept = self.department_of(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        departments = {
            dept: (counts[dept], counts[dept] / total) for dept in sorted(counts)
        }

        scores = [emp["score"] for emp in emps]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_statistics(self, employees=None):
        """Print summary statistics to the terminal."""
        stats = self.get_statistics(employees)
        if stats["total"] == 0:
            print("暂无员工数据。")
            return
        print("\n=== 员工名单统计 ===")
        print(f"员工总人数: {stats['total']}")
        print("部门人数及占比（部门代码取员工编号前两位）:")
        rows = [
            [dept, count, f"{ratio * 100:.2f}%"]
            for dept, (count, ratio) in stats["departments"].items()
        ]
        print(format_table(["部门", "人数", "占比"], rows))
        print(
            f"参与积分 - 最大值: {stats['score_max']}  "
            f"最小值: {stats['score_min']}  "
            f"平均值: {stats['score_avg']:.2f}"
        )

    # ----------------------------------------------------------- preview/query
    def preview(self, descending=False, limit=10):
        """Return up to `limit` records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def print_preview(self, descending=False):
        """Print the top 10 records sorted by tenure."""
        if not self.employees:
            print("暂无员工数据，请先导入员工名单。")
            return
        records = self.preview(descending=descending)
        order_text = "降序" if descending else "升序"
        print(f"\n=== 工龄{order_text}预览（前{len(records)}条）===")
        rows = [
            [i, e["name"], e["employee_id"], self.department_of(e["employee_id"]),
             e["score"], e["tenure"]]
            for i, e in enumerate(records, start=1)
        ]
        print(format_table(["序号", "姓名", "员工编号", "部门", "积分", "工龄(月)"], rows))

    def query_by_id(self, employee_id):
        """Return the employee with the exact ID, or None if not found."""
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None
