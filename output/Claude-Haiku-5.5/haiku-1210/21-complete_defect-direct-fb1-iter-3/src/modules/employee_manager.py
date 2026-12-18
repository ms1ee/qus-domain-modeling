"""Employee list management: import, validation, statistics, preview and query."""

import csv
from collections import Counter

from utils.file_utils import FileUtils
from utils.formatter import format_table


HEADER_NAMES = {"name", "姓名"}
EXPECTED_FIELD_COUNT = 4
PREVIEW_LIMIT = 10


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be parsed; the message is in Chinese."""


def get_department(employee_id: str) -> str:
    """Department is parsed from the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Holds the imported employee list and provides statistics and queries."""

    def __init__(self) -> None:
        self.employees = []
        self.source_path = None
        self._file_utils = FileUtils()

    # ----------------------------------------------------------------- import
    def import_file(self, path: str) -> list:
        """Import a CSV/TXT file. On any error the previous list is kept."""
        lines = self._file_utils.read_lines(path)
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_path = path
        return employees

    def parse_lines(self, lines) -> list:
        """Parse raw lines into employee dicts. Raises EmployeeImportError."""
        employees = []
        seen_ids = set()
        first_content_line = True
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip().lstrip("\ufeff")
            if not text:
                continue
            fields = self._split_fields(text)
            if first_content_line:
                first_content_line = False
                if fields and fields[0].strip().lower() in HEADER_NAMES:
                    continue  # header row
            if len(fields) < EXPECTED_FIELD_COUNT:
                raise EmployeeImportError(
                    f"导入失败（第{line_no}行）：字段缺失，每行必须包含姓名、员工编号、参与积分、在职月数四个字段。"
                )
            if len(fields) > EXPECTED_FIELD_COUNT:
                raise EmployeeImportError(
                    f"导入失败（第{line_no}行）：字段数量过多，每行必须且只能包含四个字段。"
                )
            name, emp_id, score_text, tenure_text = (f.strip() for f in fields)
            if not name:
                raise EmployeeImportError(f"导入失败（第{line_no}行）：姓名不能为空。")
            if not emp_id or not emp_id.isdigit() or len(emp_id) < 2:
                raise EmployeeImportError(
                    f"导入失败（第{line_no}行）：员工编号格式错误，应为至少两位的数字。"
                )
            if emp_id in seen_ids:
                raise EmployeeImportError(f"导入失败（第{line_no}行）：员工编号 {emp_id} 重复。")
            score = self._parse_non_negative_int(score_text)
            if score is None:
                raise EmployeeImportError(
                    f"导入失败（第{line_no}行）：参与积分必须为非负整数，当前值为 '{score_text}'。"
                )
            tenure = self._parse_non_negative_int(tenure_text)
            if tenure is None:
                raise EmployeeImportError(
                    f"导入失败（第{line_no}行）：在职月数必须为非负整数，当前值为 '{tenure_text}'。"
                )
            seen_ids.add(emp_id)
            employees.append(
                {"name": name, "employee_id": emp_id, "score": score, "tenure": tenure}
            )
        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(text: str) -> list:
        text = text.replace("，", ",")
        if "," in text:
            return next(csv.reader([text]))
        if "\t" in text:
            return text.split("\t")
        return text.split()

    @staticmethod
    def _parse_non_negative_int(value: str):
        value = value.strip()
        try:
            number = int(value)
        except ValueError:
            return None
        if number < 0:
            return None
        return number

    # ------------------------------------------------------------- statistics
    def summary(self, employees=None) -> dict:
        """Return summary statistics: total, department ratios (%), score max/min/avg."""
        emps = self.employees if employees is None else list(employees)
        total = len(emps)
        counts = Counter(get_department(e["employee_id"]) for e in emps)
        ratios = {}
        for dept in sorted(counts):
            ratios[dept] = round(counts[dept] / total * 100, 2) if total else 0.0
        scores = [e["score"] for e in emps]
        if scores:
            score_stats = {
                "max": max(scores),
                "min": min(scores),
                "avg": round(sum(scores) / len(scores), 2),
            }
        else:
            score_stats = {"max": 0, "min": 0, "avg": 0.0}
        return {
            "total": total,
            "department_counts": dict(sorted(counts.items())),
            "department_ratios": ratios,
            "score_stats": score_stats,
        }

    def print_summary(self) -> None:
        stats = self.summary()
        print("\n==== Employee List Summary ====")
        print(f"Total number of people: {stats['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        rows = [
            [dept, stats["department_counts"][dept], f"{stats['department_ratios'][dept]:.2f}%"]
            for dept in stats["department_counts"]
        ]
        print(format_table(["Department", "Headcount", "Ratio"], rows))
        s = stats["score_stats"]
        print("Participation points distribution:")
        print(f"  Maximum: {s['max']}   Minimum: {s['min']}   Average: {s['avg']:.2f}")

    # ---------------------------------------------------------------- preview
    def get_preview(self, order: str = "desc", limit: int = PREVIEW_LIMIT) -> list:
        """Top records sorted by length of employment (order: 'asc' or 'desc')."""
        reverse = order != "asc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)
        return ordered[:limit]

    def print_preview(self, order: str = "desc") -> None:
        records = self.get_preview(order=order)
        label = "ascending" if order == "asc" else "descending"
        print(f"\nTop {len(records)} records sorted by length of employment ({label}):")
        rows = [
            [i, e["name"], e["employee_id"], get_department(e["employee_id"]), e["score"], e["tenure"]]
            for i, e in enumerate(records, start=1)
        ]
        print(format_table(["#", "Name", "Employee ID", "Department", "Points", "Tenure (months)"], rows))

    # ------------------------------------------------------------------ query
    def find_by_id(self, employee_id: str):
        for employee in self.employees:
            if employee["employee_id"] == str(employee_id).strip():
                return employee
        return None

    @staticmethod
    def print_employee(employee: dict) -> None:
        print("\nEmployee details:")
        print(f"  Name: {employee['name']}")
        print(f"  Employee ID: {employee['employee_id']}")
        print(f"  Department: {get_department(employee['employee_id'])}")
        print(f"  Participation points: {employee['score']}")
        print(f"  Length of employment (months): {employee['tenure']}")
