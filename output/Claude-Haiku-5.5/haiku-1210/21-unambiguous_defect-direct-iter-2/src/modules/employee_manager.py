"""Employee list import, statistics, preview and query."""

import csv
from collections import Counter

from utils.file_utils import FileUtils


HEADER_NAMES = {"name", "姓名"}


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


def get_department(employee_id):
    """Department code parsed from the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeManager:
    """Manages the loaded employee list."""

    def __init__(self):
        self._employees = []
        self._by_id = {}

    @property
    def employees(self):
        """Return a copy of the loaded employee dictionaries."""
        return list(self._employees)

    def has_data(self):
        """True when an employee list has been successfully imported."""
        return bool(self._employees)

    def import_file(self, path):
        """Import a CSV/text employee file. Returns the number of employees.

        The current list is replaced only if the whole import succeeds.
        """
        try:
            lines = FileUtils().read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}")
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}")
        employees = self.parse_lines(lines)
        self._employees = employees
        self._by_id = {e["employee_id"]: e for e in employees}
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw lines into employee dictionaries, raising on any error."""
        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)
            if first_record and fields and fields[0].strip().lower() in HEADER_NAMES:
                first_record = False
                continue
            first_record = False

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行缺少字段：每行必须包含姓名、工号、参与积分、在职月数四个字段。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段数量超过四个，请检查分隔符。"
                )

            name, emp_id, score_text, tenure_text = [f.strip() for f in fields]
            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少字段：姓名为空。")
            if not emp_id:
                raise EmployeeImportError(f"第{line_no}行缺少字段：工号为空。")
            if not score_text:
                raise EmployeeImportError(f"第{line_no}行缺少字段：参与积分为空。")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行缺少字段：在职月数为空。")
            if len(emp_id) < 2 or not (emp_id[0].isdigit() and emp_id[1].isdigit()):
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：工号前两位必须为数字（用于识别部门）。"
                )
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{emp_id}。")
            seen_ids.add(emp_id)

            score = self._parse_non_negative_int(score_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "在职月数")

            employees.append(
                {
                    "name": name,
                    "employee_id": emp_id,
                    "score": score,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            return next(csv.reader([line]))
        if "\t" in line:
            return line.split("\t")
        return line.split()

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_name):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：{field_name}必须为整数，实际为“{text}”。"
            )
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行格式错误：{field_name}不能为负数。")
        return value

    def find_by_id(self, employee_id):
        """Return the employee with the given ID, or None."""
        return self._by_id.get(str(employee_id).strip())

    def summary(self):
        """Compute summary statistics for the loaded list."""
        total = len(self._employees)
        counts = Counter(get_department(e["employee_id"]) for e in self._employees)
        departments = []
        for dept in sorted(counts):
            departments.append((dept, counts[dept], counts[dept] / total if total else 0.0))
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else None,
            "score_min": min(scores) if scores else None,
            "score_avg": (sum(scores) / len(scores)) if scores else None,
        }

    def print_summary(self):
        """Print summary statistics to the terminal."""
        stats = self.summary()
        print("=== Employee List Summary ===")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept, count, ratio in stats["departments"]:
            print(f"  Department {dept}: {count} ({ratio:.2%})")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    def preview(self, ascending=True, limit=10):
        """Return up to `limit` records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[:limit]

    def print_preview(self, ascending=True, limit=10):
        """Print the preview table."""
        order_text = "ascending" if ascending else "descending"
        print(f"=== Preview: top {limit} by length of employment ({order_text}) ===")
        self._print_table(self.preview(ascending, limit))

    @staticmethod
    def _print_table(records):
        if not records:
            print("No records to display.")
            return
        print(f"{'No.':<5}{'Name':<14}{'Employee ID':<14}{'Points':>8}{'Tenure(m)':>11}")
        for idx, emp in enumerate(records, 1):
            print(
                f"{idx:<5}{emp['name']:<14}{emp['employee_id']:<14}"
                f"{emp['score']:>8}{emp['tenure']:>11}"
            )

    @staticmethod
    def print_employee(emp):
        """Print the details of a single employee."""
        print(f"Name: {emp['name']}")
        print(f"Employee ID: {emp['employee_id']}")
        print(f"Department: {get_department(emp['employee_id'])}")
        print(f"Participation points: {emp['score']}")
        print(f"Length of employment (months): {emp['tenure']}")
