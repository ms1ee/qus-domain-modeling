"""Employee list import, statistics, preview and query."""
import os
from datetime import datetime

from utils.file_utils import FileUtils


class ImportFailure(Exception):
    """Raised when an employee list cannot be imported (message in Chinese)."""


class EmployeeManager:
    """Manages the employee list.

    Employee records are dicts with keys:
    "name", "employee_id", "score" (participation points), "tenure" (months).
    """

    PREVIEW_SIZE = 10
    HEADER_KEYWORDS = ("name", "employee", "points", "tenure", "姓名", "工号", "编号", "积分", "工龄")

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []
        self.source_file_name = None
        self.imported_at = None

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import a CSV/text employee list. Returns the number of imported employees.

        Any missing field or format error raises ImportFailure with a Chinese
        message and leaves the current list untouched.
        """
        if not path or not os.path.isfile(path):
            raise ImportFailure(f"导入失败：文件不存在 - {path}")
        try:
            lines = self.file_utils.read_text(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise ImportFailure(f"导入失败：无法读取文件（{exc}）")

        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_record:
                first_record = False
                if self._looks_like_header(line, fields):
                    continue
            employee = self._parse_record(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise ImportFailure(f"导入失败：第{line_no}行员工编号 {employee['employee_id']} 重复")
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise ImportFailure("导入失败：文件中没有有效的员工记录")

        self.employees = employees
        self.source_file_name = os.path.basename(path)
        self.imported_at = datetime.now()
        return len(employees)

    def _split_fields(self, line):
        line = line.replace("，", ",")
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        elif ";" in line:
            parts = line.split(";")
        else:
            parts = line.split()
        return [p.strip() for p in parts]

    def _looks_like_header(self, line, fields):
        lowered = line.lower()
        if len(fields) >= 3 and self._parse_int(fields[2]) is None:
            return any(keyword in lowered for keyword in self.HEADER_KEYWORDS)
        return False

    def _parse_record(self, fields, line_no):
        field_names = ["姓名", "员工编号", "参与积分", "工龄（月）"]
        if len(fields) < 4:
            raise ImportFailure(
                f"导入失败：第{line_no}行格式错误，缺少字段（需要：姓名、员工编号、参与积分、工龄）"
            )
        if len(fields) > 4:
            raise ImportFailure(f"导入失败：第{line_no}行格式错误，字段数量过多（应为4个字段）")
        for label, value in zip(field_names, fields):
            if not value:
                raise ImportFailure(f"导入失败：第{line_no}行缺少字段“{label}”")

        name, employee_id, points_text, tenure_text = fields
        if len(employee_id) < 2:
            raise ImportFailure(f"导入失败：第{line_no}行员工编号至少需要2位（前2位为部门编码）")

        points = self._parse_int(points_text)
        if points is None:
            raise ImportFailure(f"导入失败：第{line_no}行参与积分必须为整数")
        if points < 0:
            raise ImportFailure(f"导入失败：第{line_no}行参与积分必须为非负整数")

        tenure = self._parse_int(tenure_text)
        if tenure is None:
            raise ImportFailure(f"导入失败：第{line_no}行工龄（月）必须为整数")
        if tenure < 0:
            raise ImportFailure(f"导入失败：第{line_no}行工龄（月）必须为非负整数")

        return {"name": name, "employee_id": employee_id, "score": points, "tenure": tenure}

    @staticmethod
    def _parse_int(text):
        try:
            return int(text.strip())
        except (ValueError, AttributeError):
            return None

    # -------------------------------------------------------------- utilities
    def has_data(self):
        return bool(self.employees)

    @staticmethod
    def department_code(employee):
        return employee["employee_id"][:2]

    # -------------------------------------------------------------- statistics
    def get_statistics(self):
        total = len(self.employees)
        counts = {}
        for emp in self.employees:
            code = self.department_code(emp)
            counts[code] = counts.get(code, 0) + 1
        departments = {
            code: {"headcount": count, "ratio": (count / total) if total else 0.0}
            for code, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self.employees]
        points = {
            "max": max(scores) if scores else 0,
            "min": min(scores) if scores else 0,
            "average": (sum(scores) / total) if total else 0.0,
        }
        return {"total": total, "departments": departments, "points": points}

    def display_statistics(self):
        stats = self.get_statistics()
        print("=== Employee List Summary ===")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for code, info in stats["departments"].items():
            print(f"  Dept {code}: {info['headcount']} ({info['ratio'] * 100:.2f}%)")
        points = stats["points"]
        print("Participation points distribution:")
        print(f"  Maximum: {points['max']}")
        print(f"  Minimum: {points['min']}")
        print(f"  Average: {points['average']:.2f}")

    # ----------------------------------------------------------------- preview
    def preview(self, descending=False, size=None):
        size = self.PREVIEW_SIZE if size is None else size
        ranked = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ranked[:size]

    def display_preview(self, descending=False):
        order = "descending" if descending else "ascending"
        records = self.preview(descending=descending)
        print(f"=== Preview: Top {self.PREVIEW_SIZE} by length of employment ({order}) ===")
        self._print_table(records)

    def query_by_id(self, employee_id):
        target = (employee_id or "").strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    def _print_table(self, records):
        if not records:
            print("  No records.")
            return
        print(f"  {'No.':<5}{'Name':<16}{'ID':<12}{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}")
        for idx, emp in enumerate(records, start=1):
            print(
                f"  {idx:<5}{emp['name']:<16}{emp['employee_id']:<12}"
                f"{self.department_code(emp):<6}{emp['score']:<8}{emp['tenure']:<10}"
            )
