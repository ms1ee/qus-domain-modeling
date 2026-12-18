"""Employee list import, statistics, preview and query."""

import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


def get_department(employee):
    """Department code is the first 2 characters of the employee ID."""
    return employee["employee_id"][:2]


def _is_int(text):
    try:
        int(text)
        return True
    except ValueError:
        return False


class EmployeeManager:
    DEPARTMENT_DIGITS = 2
    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self.source_file_name = None
        self.imported_at = None
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import a CSV/TXT employee list. Returns the number of imported records."""
        if not os.path.isfile(path):
            raise EmployeeImportError(f"导入失败：文件不存在：{path}")
        try:
            lines = self._file_utils.read_lines(path)
        except OSError as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件（{exc}）。") from exc

        employees = []
        seen_ids = set()
        first_content_line = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_content_line:
                first_content_line = False
                if len(fields) == 4 and not _is_int(fields[2]) and not _is_int(fields[3]):
                    continue  # header line
            record = self._parse_record(fields, line_no)
            if record["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行员工编号重复：{record['employee_id']}"
                )
            seen_ids.add(record["employee_id"])
            employees.append(record)

        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。")

        self.employees = employees
        self.source_file_name = os.path.basename(path)
        self.imported_at = datetime.now()
        return len(employees)

    @staticmethod
    def _split_fields(line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _parse_record(self, fields, line_no):
        if len(fields) != 4:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行字段数量错误，应包含4个字段"
                "（姓名、员工编号、参与积分、任职月数）。"
            )
        name, employee_id, points_text, tenure_text = fields
        if not name or not employee_id or not points_text or not tenure_text:
            raise EmployeeImportError(f"导入失败：第{line_no}行存在缺失字段。")
        if not _is_int(points_text):
            raise EmployeeImportError(f"导入失败：第{line_no}行参与积分必须为整数。")
        if not _is_int(tenure_text):
            raise EmployeeImportError(f"导入失败：第{line_no}行任职月数必须为整数。")
        points = int(points_text)
        tenure = int(tenure_text)
        if points < 0 or tenure < 0:
            raise EmployeeImportError(f"导入失败：第{line_no}行参与积分和任职月数不能为负数。")
        if len(employee_id) < self.DEPARTMENT_DIGITS:
            raise EmployeeImportError(f"导入失败：第{line_no}行员工编号格式不正确。")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    # ------------------------------------------------------------- statistics
    def get_summary(self):
        total = len(self.employees)
        counts = Counter(get_department(emp) for emp in self.employees)
        departments = [
            {
                "code": code,
                "headcount": counts[code],
                "headcount_ratio": counts[code] / total if total else 0.0,
            }
            for code in sorted(counts)
        ]
        if total:
            scores = [emp["score"] for emp in self.employees]
            points = {
                "max": max(scores),
                "min": min(scores),
                "average": sum(scores) / total,
            }
        else:
            points = {"max": 0, "min": 0, "average": 0.0}
        return {"total": total, "departments": departments, "points": points}

    def print_summary(self):
        summary = self.get_summary()
        print("\n=== Employee List Summary ===")
        print(f"Total number of people: {summary['total']}")
        print("Department headcount ratios:")
        for dept in summary["departments"]:
            print(f"  {dept['code']}: {dept['headcount']} "
                  f"({dept['headcount_ratio']:.2%})")
        points = summary["points"]
        print("Participation points distribution:")
        print(f"  Maximum: {points['max']}")
        print(f"  Minimum: {points['min']}")
        print(f"  Average: {points['average']:.2f}")

    # ---------------------------------------------------------- preview/query
    def preview(self, descending=True):
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        top = ordered[:self.PREVIEW_SIZE]
        order_text = "descending" if descending else "ascending"
        print(f"\n=== Top {self.PREVIEW_SIZE} records by tenure ({order_text}) ===")
        self._print_table(top)
        return top

    def query_by_id(self, employee_id):
        key = employee_id.strip()
        for emp in self.employees:
            if emp["employee_id"] == key:
                return emp
        return None

    def print_employee(self, employee):
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {get_department(employee)}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment (months): {employee['tenure']}")

    def _print_table(self, employees):
        print(f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}"
              f"{'Points':>8}{'Tenure(m)':>11}")
        for index, emp in enumerate(employees, start=1):
            print(f"{index:<5}{emp['name']:<16}{emp['employee_id']:<14}"
                  f"{get_department(emp):<6}{emp['score']:>8}{emp['tenure']:>11}")
