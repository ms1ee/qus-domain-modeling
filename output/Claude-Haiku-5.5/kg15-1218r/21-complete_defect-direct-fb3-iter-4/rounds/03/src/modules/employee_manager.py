"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils

SEPARATOR_PATTERN = re.compile(r"[,，;；\t]")
HEADER_NAMES = {"name", "姓名"}
EMPLOYEE_ID_PATTERN = re.compile(r"\d{2,}")


def department_of(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeManager:
    """Manages the employee list loaded from a CSV/text file."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []

    # ------------------------------------------------------------------ import
    def parse_text(self, text):
        """Parse CSV/text content into a list of employee dicts.

        Each non-empty line must contain: name, employee ID, participation
        points (integer), length of employment in months (integer).
        Raises ValueError with a Chinese message on any format problem.
        """
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip().lstrip("\ufeff").strip()
            if not line:
                continue

            fields = [field.strip() for field in SEPARATOR_PATTERN.split(line)]
            is_first = first_record
            first_record = False

            if is_first and fields[0].lower() in HEADER_NAMES:
                continue  # optional header line

            if len(fields) != 4 or any(field == "" for field in fields):
                raise ValueError(
                    f"第{line_no}行格式错误：每行必须包含姓名、员工编号、"
                    "参与积分、工龄（月）四个字段，且不能缺失。"
                )

            name, employee_id, score_text, tenure_text = fields

            if not EMPLOYEE_ID_PATTERN.fullmatch(employee_id):
                raise ValueError(f"第{line_no}行员工编号格式错误：必须为至少两位数字。")
            if employee_id in seen_ids:
                raise ValueError(f"第{line_no}行员工编号重复：{employee_id}。")
            seen_ids.add(employee_id)

            try:
                score = int(score_text)
                tenure = int(tenure_text)
            except ValueError:
                raise ValueError(f"第{line_no}行参与积分和工龄必须为整数。")

            if score < 0 or tenure < 0:
                raise ValueError(f"第{line_no}行参与积分和工龄不能为负数。")

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise ValueError("文件中没有有效的员工记录。")
        return employees

    def import_file(self, path):
        """Import an employee file. Returns True on success, False otherwise."""
        try:
            text = self.file_utils.read_text(path)
            self.employees = self.parse_text(text)
        except (OSError, ValueError) as error:
            self.employees = []
            print(f"导入失败，已终止导入：{error}")
            return False
        print(f"导入成功，共导入 {len(self.employees)} 条员工记录。")
        return True

    # ----------------------------------------------------------------- stats
    def print_summary(self):
        """Print total headcount, department ratios and points statistics."""
        if not self.employees:
            print("暂无员工数据。")
            return

        total = len(self.employees)
        print("\n===== 员工名单统计 =====")
        print(f"员工总人数：{total}")

        department_counts = Counter(
            department_of(e["employee_id"]) for e in self.employees
        )
        print("部门人数占比：")
        for dept in sorted(department_counts):
            count = department_counts[dept]
            print(f"  部门 {dept}: {count} 人 ({count / total * 100:.2f}%)")

        scores = [e["score"] for e in self.employees]
        print("参与积分分布：")
        print(f"  最大值：{max(scores)}")
        print(f"  最小值：{min(scores)}")
        print(f"  平均值：{sum(scores) / total:.2f}")

    # --------------------------------------------------------------- preview
    def preview_top10(self, order="desc"):
        """Show top 10 records sorted by length of employment."""
        if not self.employees:
            print("暂无员工数据。")
            return []
        reverse = order == "desc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)
        top = ordered[:10]
        label = "降序" if reverse else "升序"
        print(f"\n工龄排序前 10 条记录（{label}）：")
        self._print_rows(top)
        return top

    def query_by_id(self, employee_id):
        """Return the employee with the exact ID, or None."""
        for employee in self.employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None

    def print_employee(self, employee):
        self._print_rows([employee])

    def _print_rows(self, rows):
        header = f"{'序号':<6}{'姓名':<10}{'工号':<12}{'部门':<6}{'积分':<8}{'工龄(月)':<8}"
        print(header)
        for index, e in enumerate(rows, start=1):
            print(
                f"{index:<6}{e['name']:<10}{e['employee_id']:<12}"
                f"{department_of(e['employee_id']):<6}{e['score']:<8}{e['tenure']:<8}"
            )
