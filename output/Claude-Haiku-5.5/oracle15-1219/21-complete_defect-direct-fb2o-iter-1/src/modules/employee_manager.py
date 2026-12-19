"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils


HEADER_KEYWORDS = (
    "name", "employee", "points", "score", "tenure", "employment",
    "姓名", "工号", "积分", "工龄",
)
FIELD_SEPARATOR_PATTERN = re.compile(r"[,\t;，；]")


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported. The message is in Chinese."""


def get_department(employee):
    """Department is derived from the first 2 digits of the employee ID."""
    return str(employee["employee_id"])[:2]


def _parse_non_negative_int(value):
    text = str(value).strip()
    if not re.fullmatch(r"[+-]?\d+", text):
        return None
    number = int(text)
    if number < 0:
        return None
    return number


def _format_row(index, employee):
    return "{:<5} {:<12} {:<12} {:<6} {:>8} {:>8}".format(
        index,
        employee["name"],
        employee["employee_id"],
        get_department(employee),
        employee["score"],
        employee["tenure"],
    )


class EmployeeManager:
    """Manages the loaded employee list."""

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path):
        """Import an employee CSV/TXT file. Returns the number of imported records."""
        try:
            text = self.file_utils.read_text(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}，导入已终止。")
        except (OSError, ValueError):
            raise EmployeeImportError("文件读取失败或编码不受支持，导入已终止。")
        employees = self.parse_text(text)
        self.employees = employees
        return len(employees)

    def parse_text(self, text):
        """Parse text content with rows: name, employee ID, points, tenure(months)."""
        employees = []
        first_content_line = True
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip().lstrip("\ufeff").strip()
            if not line:
                continue
            fields = [field.strip() for field in FIELD_SEPARATOR_PATTERN.split(line)]

            if first_content_line:
                first_content_line = False
                lowered = line.lower()
                if any(keyword in lowered for keyword in HEADER_KEYWORDS):
                    continue  # header row

            if len(fields) < 4 or any(not field for field in fields[:4]):
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：缺少必要字段（姓名、工号、积分、工龄），导入已终止。"
                )

            name, employee_id, score_text, tenure_text = fields[:4]

            score = _parse_non_negative_int(score_text)
            if score is None:
                raise EmployeeImportError(
                    f"第{line_no}行参与积分格式错误：'{score_text}' 必须为非负整数，导入已终止。"
                )

            tenure = _parse_non_negative_int(tenure_text)
            if tenure is None:
                raise EmployeeImportError(
                    f"第{line_no}行工龄格式错误：'{tenure_text}' 必须为非负整数（月数），导入已终止。"
                )

            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：'{employee_id}' 长度不足，导入已终止。"
                )

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")
        return employees

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def get_statistics(self):
        total = len(self.employees)
        dept_counts = Counter(get_department(e) for e in self.employees)
        departments = {
            dept: (count, count / total if total else 0.0)
            for dept, count in sorted(dept_counts.items())
        }
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / total) if total else 0.0,
        }

    def show_statistics(self):
        if not self.employees:
            print("No employees loaded.")
            return
        stats = self.get_statistics()
        print("\n--- Employee Statistics ---")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios (by first 2 digits of employee ID):")
        for dept, (count, ratio) in stats["departments"].items():
            print(f"  Dept {dept}: {count} person(s), {ratio * 100:.2f}%")
        print("Participation points distribution:")
        print(f"  Max: {stats['score_max']}")
        print(f"  Min: {stats['score_min']}")
        print(f"  Avg: {stats['score_avg']:.2f}")
        print()

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview(self, descending=False):
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:self.PREVIEW_SIZE]

    def show_preview(self, descending=False):
        if not self.employees:
            print("No employees loaded.")
            return
        rows = self.preview(descending=descending)
        order_text = "descending" if descending else "ascending"
        print(f"\n--- Preview: top {len(rows)} by length of employment ({order_text}) ---")
        print("{:<5} {:<12} {:<12} {:<6} {:>8} {:>8}".format(
            "No.", "Name", "Emp ID", "Dept", "Points", "Tenure"))
        for index, employee in enumerate(rows, start=1):
            print(_format_row(index, employee))
        print()

    def query(self, employee_id):
        target = str(employee_id).strip()
        for employee in self.employees:
            if str(employee["employee_id"]).strip() == target:
                return employee
        return None

    def show_query(self, employee_id):
        employee = self.query(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print("\n--- Employee Record ---")
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {get_department(employee)}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment (months): {employee['tenure']}")
        print()
