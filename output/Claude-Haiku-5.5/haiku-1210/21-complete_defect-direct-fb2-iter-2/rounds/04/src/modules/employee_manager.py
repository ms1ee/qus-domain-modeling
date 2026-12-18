"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported (message in Chinese)."""


class EmployeeManager:
    """Manages the loaded employee list."""

    FIELD_SPLIT = re.compile(r"[,\t;，]")
    SCORE_RE = re.compile(r"^-?\d+$")
    TENURE_RE = re.compile(r"^\d+$")
    HEADER_NAMES = {"name", "姓名"}

    def __init__(self):
        self.employees = []
        self.file_utils = FileUtils()

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path):
        """Import a CSV/TXT employee file. Returns the number of records loaded."""
        try:
            lines = self.file_utils.read_text(path)
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}。导入已终止。") from exc
        employees = self.parse_lines(lines)
        self.employees = employees
        return len(employees)

    def parse_lines(self, lines):
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue

            fields = [field.strip() for field in self.FIELD_SPLIT.split(line)]

            if first_record:
                first_record = False
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：需要包含姓名、工号、参与积分、在职月数四个字段，"
                    f"实际为{len(fields)}个字段。导入已终止。"
                )

            name, emp_id, score_text, tenure_text = fields
            labels = (
                ("姓名", name),
                ("工号", emp_id),
                ("参与积分", score_text),
                ("在职月数", tenure_text),
            )
            missing = [label for label, value in labels if not value]
            if missing:
                raise EmployeeImportError(
                    f"第{line_no}行缺少字段：{'、'.join(missing)}。导入已终止。"
                )

            if not self.SCORE_RE.match(score_text):
                raise EmployeeImportError(
                    f"第{line_no}行参与积分必须为整数，当前值为'{score_text}'。导入已终止。"
                )
            if not self.TENURE_RE.match(tenure_text):
                raise EmployeeImportError(
                    f"第{line_no}行在职月数必须为非负整数，当前值为'{tenure_text}'。导入已终止。"
                )
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号'{emp_id}'重复。导入已终止。")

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
            raise EmployeeImportError("文件中没有有效的员工记录。导入已终止。")
        return employees

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    @staticmethod
    def department_of(employee):
        return employee["employee_id"][:2]

    def compute_statistics(self):
        total = len(self.employees)
        if total == 0:
            return None
        dept_counts = Counter(self.department_of(e) for e in self.employees)
        dept_counts = dict(sorted(dept_counts.items()))
        dept_ratios = {dept: count / total * 100 for dept, count in dept_counts.items()}
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "department_counts": dept_counts,
            "department_ratios": dept_ratios,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_summary(self):
        stats = self.compute_statistics()
        if stats is None:
            print("No employee data loaded.")
            return
        print("\n--- Employee Summary ---")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept, count in stats["department_counts"].items():
            ratio = stats["department_ratios"][dept]
            print(f"  Dept {dept}: {count} ({ratio:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    # ------------------------------------------------------------------
    # Preview and query
    # ------------------------------------------------------------------
    def preview(self, order="asc", limit=10):
        """Return up to `limit` records sorted by length of employment."""
        reverse = order == "desc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)
        return ordered[:limit]

    def query_by_id(self, employee_id):
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None
