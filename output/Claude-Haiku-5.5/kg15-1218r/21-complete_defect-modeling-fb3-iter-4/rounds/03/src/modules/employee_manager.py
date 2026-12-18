"""Employee list import, summary statistics, preview and query."""
import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils

HEADER_KEYWORDS = {"姓名", "name", "工号", "员工编号", "员工工号", "employee_id", "id"}


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


def department_code(employee_id):
    """Return the department code: the first 2 characters of the employee ID."""
    return employee_id[:2]


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []
        self.source_file = None
        self.imported_at = None

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import an employee list from a CSV/TXT file and return the employee dicts."""
        path = path.strip().strip('"').strip("'")
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            text = self.file_utils.read_text_file(path)
        except ValueError as exc:
            raise EmployeeImportError(str(exc)) from exc
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc

        employees = self.parse_text(text)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return employees

    def parse_text(self, text):
        """Parse CSV/text content into a list of employee dicts. Raises EmployeeImportError."""
        rows = []
        for line_no, raw in enumerate(text.splitlines(), start=1):
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue
            rows.append((line_no, stripped))
        if not rows:
            raise EmployeeImportError("文件为空，没有可导入的员工记录")

        start = 0
        if self._is_header(self._split_fields(rows[0][1])):
            start = 1

        employees = []
        seen_ids = set()
        for line_no, raw in rows[start:]:
            fields = self._split_fields(raw)
            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：需要4个字段（姓名、工号、参与积分、入职月数），"
                    f"实际为{len(fields)}个字段"
                )
            name, employee_id, points_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少字段：姓名为空")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行缺少字段：工号为空")
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号前两位应为数字部门代码，当前为“{employee_id}”"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：“{employee_id}”")
            points = self._parse_non_negative_int(points_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "入职月数", line_no)
            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _is_header(fields):
        return bool(fields) and fields[0].lower() in HEADER_KEYWORDS

    @staticmethod
    def _parse_non_negative_int(text, field_name, line_no):
        if text == "":
            raise EmployeeImportError(f"第{line_no}行缺少字段：{field_name}为空")
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：{field_name}必须为整数，当前为“{text}”"
            ) from None
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行格式错误：{field_name}不能为负数")
        return value

    # --------------------------------------------------------------- statistics
    def _employees_or_default(self, employees):
        return employees if employees is not None else self.employees

    def build_summary(self, employees=None):
        """Compute total count, department headcount ratios and points statistics."""
        emps = self._employees_or_default(employees)
        total = len(emps)
        counts = Counter(department_code(e["employee_id"]) for e in emps)
        departments = [(code, counts[code], counts[code] / total) for code in sorted(counts)]
        if emps:
            points = [e["score"] for e in emps]
            points_stats = {
                "max": max(points),
                "min": min(points),
                "avg": sum(points) / total,
            }
        else:
            points_stats = {"max": 0, "min": 0, "avg": 0.0}
        return {"total": total, "departments": departments, "points": points_stats}

    def print_summary(self, employees=None):
        """Print summary statistics of the employee list."""
        emps = self._employees_or_default(employees)
        if not emps:
            print("当前没有已导入的员工名单。")
            return
        summary = self.build_summary(emps)
        print("\n========== 名单统计 ==========")
        if self.source_file:
            print(f"数据来源：{self.source_file}")
        print(f"员工总人数：{summary['total']}")
        print("部门人数及占比（部门代码为工号前两位）：")
        for code, count, ratio in summary["departments"]:
            print(f"  部门 {code}：{count} 人（{ratio * 100:.2f}%）")
        points = summary["points"]
        print("参与积分分布：")
        print(f"  最大值：{points['max']}")
        print(f"  最小值：{points['min']}")
        print(f"  平均值：{points['avg']:.2f}")
        print("==============================")

    # ------------------------------------------------------------ preview/query
    def preview(self, employees=None, descending=False, limit=10):
        """Return up to `limit` employees sorted by length of employment."""
        emps = self._employees_or_default(employees)
        ordered = sorted(emps, key=lambda e: (e["tenure"], e["employee_id"]), reverse=descending)
        return ordered[:limit]

    def print_preview(self, employees=None, descending=False, limit=10):
        """Print the top records sorted by length of employment."""
        rows = self.preview(employees, descending, limit)
        order_text = "降序" if descending else "升序"
        if not rows:
            print("当前没有可预览的员工记录。")
            return
        print(f"\n========== 名单预览（按入职月数{order_text}，前{len(rows)}条）==========")
        self._print_table(rows)

    def find_by_id(self, employee_id, employees=None):
        """Return the employee dict matching the employee ID, or None."""
        emps = self._employees_or_default(employees)
        target = employee_id.strip()
        for emp in emps:
            if emp["employee_id"] == target:
                return emp
        return None

    def query_by_id(self, employee_id, employees=None):
        """Print the employee matching the employee ID."""
        emp = self.find_by_id(employee_id, employees)
        if emp is None:
            print(f"未找到工号为“{employee_id}”的员工。")
            return None
        print("\n========== 员工查询结果 ==========")
        self._print_table([emp])
        return emp

    @staticmethod
    def _print_table(rows):
        print(f"{'工号':<12}{'姓名':<12}{'部门':<8}{'参与积分':<10}{'入职月数':<10}")
        for emp in rows:
            print(
                f"{emp['employee_id']:<12}{emp['name']:<12}"
                f"{department_code(emp['employee_id']):<8}"
                f"{emp['score']:<10}{emp['tenure']:<10}"
            )
