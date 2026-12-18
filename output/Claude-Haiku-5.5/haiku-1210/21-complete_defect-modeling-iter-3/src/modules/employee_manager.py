"""Employee list management: import, statistics, preview and query."""

import re
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported. The message is in Chinese."""


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10
    FIELD_COUNT = 4
    HEADER_KEYWORDS = ("name", "employee", "姓名", "工号", "员工")
    DELIMITER_PATTERN = re.compile(r"[,，;\t]")
    EMPLOYEE_ID_PATTERN = re.compile(r"\d{2}[0-9A-Za-z]*")
    INT_PATTERN = re.compile(r"[+-]?\d+")

    def __init__(self):
        self.employees = []
        self.source_file = None
        self.imported_at = None
        self._file_utils = FileUtils()

    # ----- import -----

    def import_file(self, path):
        """Import employees from a CSV/text file. Returns the number of records loaded."""
        lines = self._file_utils.read_text_lines(path)
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw text lines into employee dicts. Raises EmployeeImportError on bad data."""
        employees = []
        seen_ids = set()
        first_data_line = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.replace("\ufeff", "").strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_data_line:
                first_data_line = False
                if self._is_header(fields):
                    continue
            if len(fields) < self.FIELD_COUNT or any(f == "" for f in fields):
                raise EmployeeImportError(
                    f"导入失败：第 {line_no} 行字段缺失，每行必须包含姓名、员工编号、"
                    f"参与积分、在职月数共 {self.FIELD_COUNT} 个字段。"
                )
            if len(fields) > self.FIELD_COUNT:
                raise EmployeeImportError(
                    f"导入失败：第 {line_no} 行字段数量过多，每行应仅包含 {self.FIELD_COUNT} 个字段。"
                )
            name, employee_id, points_text, tenure_text = fields
            if not self.EMPLOYEE_ID_PATTERN.fullmatch(employee_id):
                raise EmployeeImportError(
                    f"导入失败：第 {line_no} 行员工编号格式不正确，编号必须以两位数字开头。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(
                    f"导入失败：第 {line_no} 行员工编号 {employee_id} 重复。"
                )
            points = self._parse_non_negative_int(points_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)
            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })
        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。")
        return employees

    def _split_fields(self, line):
        if self.DELIMITER_PATTERN.search(line):
            return [part.strip() for part in self.DELIMITER_PATTERN.split(line)]
        return line.split()

    def _is_header(self, fields):
        if len(fields) < 3:
            return False
        if self.INT_PATTERN.fullmatch(fields[2].strip()):
            return False
        lowered = fields[0].lower()
        return any(keyword in lowered for keyword in self.HEADER_KEYWORDS)

    def _parse_non_negative_int(self, text, label, line_no):
        if not self.INT_PATTERN.fullmatch(text):
            raise EmployeeImportError(
                f"导入失败：第 {line_no} 行{label}必须为整数，实际值为“{text}”。"
            )
        value = int(text)
        if value < 0:
            raise EmployeeImportError(f"导入失败：第 {line_no} 行{label}不能为负数。")
        return value

    # ----- statistics -----

    @staticmethod
    def department_code(employee_id):
        """Department code is the first two digits of the employee ID."""
        return employee_id[:2]

    def get_statistics(self):
        total = len(self.employees)
        counter = Counter(self.department_code(e["employee_id"]) for e in self.employees)
        departments = {
            code: {
                "headcount": count,
                "ratio": count / total if total else 0.0,
            }
            for code, count in sorted(counter.items())
        }
        scores = [e["score"] for e in self.employees]
        points = {
            "max": max(scores) if scores else 0,
            "min": min(scores) if scores else 0,
            "avg": round(sum(scores) / len(scores), 2) if scores else 0.0,
        }
        return {"total": total, "departments": departments, "points": points}

    def print_statistics(self):
        if not self.employees:
            print("No employee data loaded.")
            return
        stats = self.get_statistics()
        print("\n--- Employee Statistics ---")
        print(f"Total number of people: {stats['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for code, info in stats["departments"].items():
            print(f"  Department {code}: {info['headcount']} ({info['ratio'] * 100:.2f}%)")
        points = stats["points"]
        print("Participation points distribution:")
        print(f"  Maximum: {points['max']}")
        print(f"  Minimum: {points['min']}")
        print(f"  Average: {points['avg']:.2f}")

    # ----- preview and query -----

    def preview(self, order="desc"):
        """Return the top 10 records sorted by length of employment."""
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ordered[:self.PREVIEW_SIZE]

    def print_preview(self, order="desc"):
        if not self.employees:
            print("No employee data loaded.")
            return
        records = self.preview(order)
        label = "descending" if order == "desc" else "ascending"
        print(f"\n--- Preview: top {len(records)} by length of employment ({label}) ---")
        self._print_table(records)

    def find_by_id(self, employee_id):
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None

    def print_query(self, employee_id):
        employee = self.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID {employee_id.strip()}.")
            return
        print("\n--- Employee Record ---")
        self._print_table([employee])

    def _print_table(self, records):
        header = f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':<9}{'Tenure(m)':<10}"
        print(header)
        print("-" * len(header))
        for index, e in enumerate(records, start=1):
            print(
                f"{index:<5}{e['name']:<16}{e['employee_id']:<14}"
                f"{self.department_code(e['employee_id']):<6}{e['score']:<9}{e['tenure']:<10}"
            )
