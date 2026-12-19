"""Employee list import, statistics, preview and query."""

import re

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


HEADER_NAMES = {"name", "姓名"}
SPLIT_PATTERN = re.compile(r"[,\t，]")
PREVIEW_LIMIT = 10


class EmployeeManager:
    """Manages the employee list loaded from a CSV/text file."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []

    @staticmethod
    def get_department(employee_id):
        """Department code is parsed from the first 2 digits of the employee ID."""
        return employee_id[:2]

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_from_file(self, path):
        """Import employees; each line: name, employee_id, points, tenure_months.

        Raises EmployeeImportError (with a Chinese message) on any problem.
        """
        try:
            lines = self.file_utils.read_text_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在: {path}")
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件: {exc}")

        employees = []
        seen_ids = set()
        for line_no, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line:
                continue
            fields = [part.strip() for part in SPLIT_PATTERN.split(line)]
            while fields and fields[-1] == "":
                fields.pop()

            if line_no == 1 and fields and fields[0].lower() in HEADER_NAMES:
                continue  # optional header line

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误或字段缺失：需要 姓名、工号、参与积分、工龄(月)，"
                    f"实际检测到 {len(fields)} 个字段")
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段数量超过4个")

            name, emp_id, score_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少姓名字段")
            if not emp_id:
                raise EmployeeImportError(f"第{line_no}行缺少工号字段")
            if not score_text:
                raise EmployeeImportError(f"第{line_no}行缺少参与积分字段")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行缺少工龄(月)字段")
            if len(emp_id) < 2:
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号至少需要2位（前两位为部门代码）")
            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行参与积分必须为整数: {score_text}")
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行工龄(月)必须为整数: {tenure_text}")
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行工龄(月)不能为负数")
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复: {emp_id}")
            seen_ids.add(emp_id)

            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("名单中没有有效的员工记录")

        self.employees = employees
        return list(employees)

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def compute_summary(self, employees=None):
        emps = employees if employees is not None else self.employees
        total = len(emps)
        if total == 0:
            return {
                "total": 0,
                "department_counts": {},
                "department_ratios": {},
                "score_max": None,
                "score_min": None,
                "score_avg": None,
            }
        dept_counts = {}
        for emp in emps:
            dept = self.get_department(emp["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        dept_ratios = {dept: count / total for dept, count in dept_counts.items()}
        scores = [emp["score"] for emp in emps]
        return {
            "total": total,
            "department_counts": dept_counts,
            "department_ratios": dept_ratios,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_summary(self, employees=None):
        summary = self.compute_summary(employees)
        print("---------- 名单统计信息 ----------")
        print(f"总人数: {summary['total']}")
        print("部门人数占比:")
        for dept in sorted(summary["department_counts"]):
            count = summary["department_counts"][dept]
            ratio = summary["department_ratios"][dept] * 100
            print(f"  部门 {dept}: {count} 人 ({ratio:.2f}%)")
        if summary["total"]:
            print(f"参与积分 最大值: {summary['score_max']}  "
                  f"最小值: {summary['score_min']}  "
                  f"平均值: {summary['score_avg']:.2f}")
        print("----------------------------------")

    # ------------------------------------------------------------------ #
    # Preview / query
    # ------------------------------------------------------------------ #
    def preview_by_tenure(self, descending=True, limit=PREVIEW_LIMIT):
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id):
        target = (employee_id or "").strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None
