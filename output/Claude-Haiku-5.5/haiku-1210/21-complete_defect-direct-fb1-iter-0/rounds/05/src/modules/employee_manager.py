"""Employee list import, summary statistics, preview and query."""

import csv
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported."""


FIELD_LABELS = ["姓名", "工号", "参与积分", "在职月数"]
HEADER_NAMES = {"name", "姓名"}
HEADER_IDS = {"employee_id", "employee id", "id", "工号", "员工编号"}


class EmployeeManager:
    """Manages the employee list used for the lottery."""

    PREVIEW_LIMIT = 10

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    @property
    def employees(self):
        """Return a copy of the current employee list."""
        return [dict(e) for e in self._employees]

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import employees from a CSV or text file.

        Each record must contain: name, employee ID, participation points
        (integer) and length of employment in months (integer).
        Fields may be separated by commas, tabs, or whitespace (in that order
        of detection). A header line is optional. Raises EmployeeImportError
        on any problem with the file.
        """
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}")
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}")

        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)
            if first_record:
                first_record = False
                if self._is_header(fields):
                    continue
            employee = self._parse_fields(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行：工号 {employee['employee_id']} 重复"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录")

        self._employees = employees
        return self.employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            fields = next(csv.reader([line]))
        elif "\t" in line:
            fields = line.split("\t")
        else:
            fields = line.split()
        return [f.strip() for f in fields]

    @staticmethod
    def _is_header(fields):
        return (
            len(fields) >= 2
            and fields[0].lower() in HEADER_NAMES
            and fields[1].lower() in HEADER_IDS
        )

    @staticmethod
    def _parse_fields(fields, line_no):
        if len(fields) < len(FIELD_LABELS):
            missing = FIELD_LABELS[len(fields):]
            if not missing:
                missing = FIELD_LABELS
            raise EmployeeImportError(
                f"第{line_no}行格式错误，缺少字段：{'、'.join(missing)}"
            )
        if len(fields) > len(FIELD_LABELS):
            raise EmployeeImportError(
                f"第{line_no}行格式错误：字段数量应为{len(FIELD_LABELS)}个"
            )

        empty = [FIELD_LABELS[i] for i, f in enumerate(fields) if not f]
        if empty:
            raise EmployeeImportError(
                f"第{line_no}行缺少字段：{'、'.join(empty)}"
            )

        name, employee_id, score_text, tenure_text = fields

        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeImportError(
                f"第{line_no}行工号格式错误：工号前两位应为数字"
            )

        try:
            score = int(score_text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行参与积分必须为整数")
        if score < 0:
            raise EmployeeImportError(f"第{line_no}行参与积分不能为负数")

        try:
            tenure = int(tenure_text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行在职月数必须为整数")
        if tenure < 0:
            raise EmployeeImportError(f"第{line_no}行在职月数不能为负数")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    # ----------------------------------------------------------------- summary
    def get_summary(self):
        """Return summary statistics as a dictionary."""
        total = len(self._employees)
        dept_counts = Counter(e["employee_id"][:2] for e in self._employees)
        dept_ratios = {
            dept: count / total for dept, count in sorted(dept_counts.items())
        } if total else {}
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "department_counts": dict(sorted(dept_counts.items())),
            "department_ratios": dept_ratios,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / total) if total else 0.0,
        }

    def print_summary(self):
        """Print summary statistics of the imported employee list."""
        if not self._employees:
            print("No employee data loaded.")
            return
        summary = self.get_summary()
        print("=== Employee Summary ===")
        print(f"Total employees: {summary['total']}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept, count in summary["department_counts"].items():
            ratio = summary["department_ratios"][dept] * 100
            print(f"  Dept {dept}: {count} ({ratio:.2f}%)")
        print("Participation points distribution:")
        print(f"  Max: {summary['score_max']}")
        print(f"  Min: {summary['score_min']}")
        print(f"  Avg: {summary['score_avg']:.2f}")

    # ----------------------------------------------------------------- preview
    def preview_by_tenure(self, ascending=True, limit=None):
        """Return up to `limit` records sorted by length of employment."""
        if limit is None:
            limit = self.PREVIEW_LIMIT
        ordered = sorted(
            self._employees, key=lambda e: e["tenure"], reverse=not ascending
        )
        return [dict(e) for e in ordered[:limit]]

    def print_preview(self, ascending=True):
        """Print the top 10 records sorted by length of employment."""
        if not self._employees:
            print("No employee data loaded.")
            return
        order = "ascending" if ascending else "descending"
        rows = self.preview_by_tenure(ascending=ascending)
        print(f"=== Preview (top {len(rows)} by tenure, {order}) ===")
        self._print_table(rows)

    # ------------------------------------------------------------------- query
    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None

    def print_query_result(self, employee_id):
        """Print the result of a query by employee ID."""
        employee = self.query_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID {employee_id}.")
            return
        self._print_table([employee])

    @staticmethod
    def _print_table(rows):
        print(f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}"
              f"{'Points':>8}{'Tenure(m)':>11}")
        for index, e in enumerate(rows, start=1):
            print(f"{index:<5}{e['name']:<16}{e['employee_id']:<14}"
                  f"{e['employee_id'][:2]:<6}{e['score']:>8}{e['tenure']:>11}")
