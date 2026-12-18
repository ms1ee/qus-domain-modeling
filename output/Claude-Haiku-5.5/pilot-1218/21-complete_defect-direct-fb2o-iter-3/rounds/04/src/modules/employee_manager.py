"""Employee list import, statistics, preview and query."""

import csv
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


class EmployeeManager:
    """Manages the employee list loaded from CSV/text files.

    Each employee is a dict with keys: "name", "employee_id", "score", "tenure".
    """

    PREVIEW_SIZE = 10
    HEADER_NAMES = {"name", "姓名"}

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._employees = []

    @property
    def employees(self):
        """Return a shallow copy of the loaded employee list."""
        return list(self._employees)

    def import_file(self, path):
        """Import employees from a CSV/text file.

        The file must contain name, employee ID, participation points (integer)
        and length of employment in months (integer) for every record.
        On any error an EmployeeImportError with a Chinese message is raised and
        the previously loaded list is left unchanged.
        """
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"导入失败：文件不存在 ({path})")
        except ValueError as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件编码 ({exc})")

        employees = self.parse_lines(lines)
        self._employees = employees
        return list(employees)

    def parse_lines(self, lines):
        """Parse raw text lines into a list of employee dicts."""
        employees = []
        seen_ids = set()
        first_record = True

        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue

            fields = self._split_fields(line)
            while len(fields) > 4 and fields[-1] == "":
                fields.pop()

            if first_record:
                first_record = False
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue

            if len(fields) < 4 or any(field == "" for field in fields[:4]):
                raise EmployeeImportError(
                    f"导入失败（第{lineno}行）：缺少必要字段，每条记录需包含"
                    "姓名、工号、参与积分、工龄四项。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"导入失败（第{lineno}行）：数据格式错误，字段数量超出四项。"
                )

            name, employee_id, score_text, tenure_text = fields
            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"导入失败（第{lineno}行）：数据格式错误，工号长度至少为2位。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(
                    f"导入失败（第{lineno}行）：数据格式错误，工号 {employee_id} 重复。"
                )

            score = self._parse_non_negative_int(score_text, "参与积分", lineno)
            tenure = self._parse_non_negative_int(tenure_text, "工龄", lineno)

            seen_ids.add(employee_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": score,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise EmployeeImportError("导入失败：名单为空，未找到有效记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            row = next(csv.reader([line]))
            return [field.strip() for field in row]
        if "\t" in line:
            return [field.strip() for field in line.split("\t")]
        return line.split()

    @staticmethod
    def _parse_non_negative_int(text, label, lineno):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(
                f"导入失败（第{lineno}行）：数据格式错误，{label}必须为整数（当前值：{text}）。"
            )
        if value < 0:
            raise EmployeeImportError(
                f"导入失败（第{lineno}行）：数据格式错误，{label}不能为负数（当前值：{text}）。"
            )
        return value

    @staticmethod
    def department_of(employee_id):
        """Return the department code (first 2 digits of the employee ID)."""
        return str(employee_id)[:2]

    def department_counts(self):
        """Return a Counter of department headcounts."""
        return Counter(self.department_of(e["employee_id"]) for e in self._employees)

    def print_summary(self):
        """Print total headcount, department ratios and points statistics."""
        if not self._employees:
            print("No employees loaded.")
            return
        total = len(self._employees)
        scores = [e["score"] for e in self._employees]
        print("\n=== Employee List Summary ===")
        print(f"Total number of people: {total}")
        print("Department headcount ratios:")
        for dept, count in sorted(self.department_counts().items()):
            print(f"  Dept {dept}: {count} ({count / total * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {max(scores)}")
        print(f"  Minimum: {min(scores)}")
        print(f"  Average: {sum(scores) / total:.2f}")

    def preview(self, descending=True):
        """Print the top 10 records sorted by length of employment.

        Returns the list of previewed employees.
        """
        if not self._employees:
            print("No employees loaded.")
            return []
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        preview_list = ordered[: self.PREVIEW_SIZE]
        order_text = "descending" if descending else "ascending"
        print(f"\n=== Preview (top {len(preview_list)} by tenure, {order_text}) ===")
        self._print_table(preview_list)
        return preview_list

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        for employee in self._employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None

    def print_query_result(self, employee_id):
        """Print the result of a precise ID query."""
        employee = self.query_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID: {employee_id}")
            return None
        self._print_table([employee])
        return employee

    def _print_table(self, employees):
        header = f"{'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<6}{'Points':<8}{'Tenure(m)'}"
        print(header)
        print("-" * len(header))
        for index, emp in enumerate(employees, start=1):
            print(
                f"{index:<5}{emp['name']:<14}{emp['employee_id']:<14}"
                f"{self.department_of(emp['employee_id']):<6}{emp['score']:<8}{emp['tenure']}"
            )
