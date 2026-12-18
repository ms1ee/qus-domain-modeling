"""Employee list import, summary statistics, preview and query."""
import os
from collections import Counter

from utils.file_utils import FileUtils
from utils.stats import mean

PREVIEW_SIZE = 10
DELIMITERS = (",", ";", "\t")
FIELD_LABELS = ("姓名", "工号", "积分", "工龄")
HEADER_KEYWORDS = {
    "name", "employee_id", "employee id", "id", "points", "score",
    "tenure", "姓名", "工号", "员工编号", "积分", "工龄",
}


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported (message is in Chinese)."""


def get_department(employee_id):
    """Department code: the first two digits of the employee ID."""
    return str(employee_id)[:2]


def _parse_non_negative_int(value, label, line_no):
    try:
        number = int(value)
    except ValueError:
        raise EmployeeImportError(
            f"第{line_no}行{label}格式错误：'{value}' 不是整数。"
        ) from None
    if number < 0:
        raise EmployeeImportError(f"第{line_no}行{label}不能为负数：{value}。")
    return number


class EmployeeManager:
    """Holds the employee list and provides import, statistics and query functions."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []

    def import_file(self, path):
        """Import employees from a CSV/text file. Returns the number of imported employees."""
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            lines = self.file_utils.read_lines(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc
        employees = self.parse_lines(lines)
        self.employees = employees
        return len(employees)

    @staticmethod
    def parse_lines(lines):
        """Parse text lines into employee dicts. Raises EmployeeImportError on any problem."""
        employees = []
        seen_ids = set()
        header_checked = False

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue

            delimiter = next((d for d in DELIMITERS if d in line), None)
            if delimiter is None:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：未找到分隔符（支持逗号、分号或制表符）。"
                    "每行必须包含姓名、工号、积分、工龄四个字段。"
                )

            fields = [f.strip() for f in line.split(delimiter)]

            if not header_checked:
                header_checked = True
                if any(f.lower() in HEADER_KEYWORDS for f in fields):
                    continue  # header row

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行字段数量错误：应包含4个字段（姓名、工号、积分、工龄），"
                    f"实际为{len(fields)}个。"
                )

            for label, value in zip(FIELD_LABELS, fields):
                if not value:
                    raise EmployeeImportError(f"第{line_no}行缺少{label}字段。")

            name, employee_id, points_raw, tenure_raw = fields

            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号前两位必须为数字（用于部门识别）。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号 {employee_id} 重复。")

            points = _parse_non_negative_int(points_raw, "积分", line_no)
            tenure = _parse_non_negative_int(tenure_raw, "工龄", line_no)

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    def department_counts(self):
        return Counter(get_department(e["employee_id"]) for e in self.employees)

    def print_summary(self):
        """Print total headcount, department ratios and points distribution."""
        if not self.employees:
            print("No employees loaded.")
            return
        total = len(self.employees)
        print("\n=== Employee Summary ===")
        print(f"Total employees: {total}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        counts = self.department_counts()
        for dept in sorted(counts):
            count = counts[dept]
            print(f"  Department {dept}: {count} ({count / total:.2%})")
        scores = [e["score"] for e in self.employees]
        print(
            "Participation points: "
            f"max={max(scores)}, min={min(scores)}, average={mean(scores):.2f}"
        )

    def preview(self, descending=False):
        """Print the top 10 records sorted by length of employment."""
        if not self.employees:
            print("No employees loaded.")
            return []
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        ordered = ordered[:PREVIEW_SIZE]
        order_text = "descending" if descending else "ascending"
        print(f"\n=== Preview: top {len(ordered)} by length of employment ({order_text}) ===")
        print(f"{'No.':>4}  {'Name':<12} {'Employee ID':<12} {'Dept':<6} {'Points':>8} {'Tenure(m)':>10}")
        for index, e in enumerate(ordered, start=1):
            print(
                f"{index:>4}  {e['name']:<12} {e['employee_id']:<12} "
                f"{get_department(e['employee_id']):<6} {e['score']:>8} {e['tenure']:>10}"
            )
        return ordered

    def find_by_id(self, employee_id):
        """Return the employee dict with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None

    @staticmethod
    def print_employee(employee):
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {get_department(employee['employee_id'])}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment: {employee['tenure']} months")
