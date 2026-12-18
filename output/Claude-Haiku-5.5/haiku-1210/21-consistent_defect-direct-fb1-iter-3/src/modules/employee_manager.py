"""Employee list import, summary statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list file is missing fields or malformed."""


HEADER_NAMES = {"name", "姓名"}
FIELD_SEPARATOR = re.compile(r"[,，\t]")
EMPLOYEE_ID_PATTERN = re.compile(r"\d{2,}")


class EmployeeManager:
    """Manages the in-memory employee list."""

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    @property
    def employees(self) -> list:
        return list(self._employees)

    def has_employees(self) -> bool:
        return bool(self._employees)

    # ----- import --------------------------------------------------------

    def import_file(self, path: str) -> int:
        """Import employees from a CSV/text file. Existing data is replaced only on success."""
        lines = self._file_utils.read_text_lines(path)
        employees = self.parse_lines(lines)
        self._employees = employees
        return len(employees)

    def parse_lines(self, lines: list) -> list:
        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = [part.strip() for part in FIELD_SEPARATOR.split(line)]
            if first_record:
                first_record = False
                if fields and fields[0].lower() in HEADER_NAMES:
                    continue
            employees.append(self._parse_record(fields, line_no, seen_ids))
        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录")
        return employees

    @staticmethod
    def _parse_int(value: str, line_no: int, label: str) -> int:
        try:
            return int(value)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行的{label}必须为整数，当前值为“{value}”")

    def _parse_record(self, fields: list, line_no: int, seen_ids: set) -> dict:
        if len(fields) != 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：应包含4个字段（姓名、员工编号、参与积分、工龄），"
                f"实际为{len(fields)}个字段"
            )
        name, employee_id, score_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"第{line_no}行缺少姓名字段")
        if not employee_id:
            raise EmployeeImportError(f"第{line_no}行缺少员工编号字段")
        if not score_text:
            raise EmployeeImportError(f"第{line_no}行缺少参与积分字段")
        if not tenure_text:
            raise EmployeeImportError(f"第{line_no}行缺少工龄字段")
        if not EMPLOYEE_ID_PATTERN.fullmatch(employee_id):
            raise EmployeeImportError(f"第{line_no}行员工编号格式错误：必须为至少两位数字")
        if employee_id in seen_ids:
            raise EmployeeImportError(f"第{line_no}行员工编号“{employee_id}”重复")
        score = self._parse_int(score_text, line_no, "参与积分")
        tenure = self._parse_int(tenure_text, line_no, "工龄")
        if score < 0 or tenure < 0:
            raise EmployeeImportError(f"第{line_no}行参与积分和工龄不能为负数")
        seen_ids.add(employee_id)
        return {"name": name, "employee_id": employee_id, "score": score, "tenure": tenure}

    # ----- statistics ----------------------------------------------------

    @staticmethod
    def department_of(employee_id: str) -> str:
        """Department is the first two digits of the employee ID."""
        return employee_id[:2]

    def build_summary(self) -> dict:
        total = len(self._employees)
        counts = Counter(self.department_of(e["employee_id"]) for e in self._employees)
        departments = {
            dept: (count, count / total) for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / total) if total else 0.0,
        }

    def format_summary(self) -> str:
        summary = self.build_summary()
        lines = [
            "----- Employee List Summary -----",
            f"Total employees: {summary['total']}",
            "Department headcount ratios:",
        ]
        for dept, (count, ratio) in summary["departments"].items():
            lines.append(f"  Dept {dept}: {count} ({ratio * 100:.2f}%)")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {summary['score_max']}")
        lines.append(f"  Minimum: {summary['score_min']}")
        lines.append(f"  Average: {summary['score_avg']:.2f}")
        return "\n".join(lines)

    # ----- preview and query --------------------------------------------

    def preview(self, ascending: bool = False, limit: int = 10) -> list:
        """Top records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[:limit]

    def query_by_id(self, employee_id: str):
        target = employee_id.strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None

    @staticmethod
    def format_records(records: list) -> str:
        if not records:
            return "(no records)"
        lines = [f"{'No.':<5}{'Name':<14}{'Employee ID':<14}{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}"]
        for index, e in enumerate(records, start=1):
            lines.append(
                f"{index:<5}{e['name']:<14}{e['employee_id']:<14}"
                f"{EmployeeManager.department_of(e['employee_id']):<6}"
                f"{e['score']:<8}{e['tenure']:<10}"
            )
        return "\n".join(lines)
