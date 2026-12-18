"""Employee list import, statistics, preview and query."""
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils

HEADER_NAMES = {"name", "姓名"}


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self):
        self.employees = []
        self.source_file_path = None
        self.imported_at = None
        self._file_utils = FileUtils()

    def import_file(self, path):
        """Import a CSV/TXT employee file. Any format error aborts the import."""
        lines = self._file_utils.read_lines(path)
        records = self.parse_lines(lines)
        self.employees = records
        self.source_file_path = path
        self.imported_at = datetime.now()
        return records

    def parse_lines(self, lines):
        """Parse raw lines into employee dicts."""
        records = []
        header_checked = False
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if not header_checked:
                header_checked = True
                if fields and fields[0].lower() in HEADER_NAMES:
                    continue
            records.append(self._parse_record(fields, line_no))
        if not records:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。")
        return records

    @staticmethod
    def _split_fields(line):
        line = line.replace("，", ",")
        if "\t" in line:
            parts = line.split("\t")
        elif "," in line:
            parts = line.split(",")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _parse_record(self, fields, line_no):
        if len(fields) < 4:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行格式错误，缺少字段。每行必须包含"
                "姓名、工号、参与积分、工龄（月）四个字段。"
            )
        if len(fields) > 4:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行格式错误，字段数量过多（应为4个字段）。"
            )
        name, employee_id, points_text, tenure_text = fields
        if not name or not employee_id or not points_text or not tenure_text:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行存在缺失字段（姓名/工号/参与积分/工龄）。"
            )
        if len(employee_id) < 2:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行工号长度不足，工号前两位用于部门划分。"
            )
        points = self._parse_non_negative_int(points_text, "参与积分", line_no)
        tenure = self._parse_non_negative_int(tenure_text, "工龄（月）", line_no)
        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_non_negative_int(text, field_label, line_no):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行的{field_label}必须为整数，当前值为“{text}”。"
            )
        if value < 0:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行的{field_label}不能为负数。"
            )
        return value

    @staticmethod
    def department_of(employee):
        """Department code = first 2 digits of the employee ID."""
        return employee["employee_id"][:2]

    def get_summary(self):
        """Compute summary statistics for the imported list."""
        if not self.employees:
            raise ValueError("尚未导入员工名单。")
        total = len(self.employees)
        counts = Counter(self.department_of(e) for e in self.employees)
        departments = [
            {"code": code, "headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        ]
        points = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(points),
            "min_points": min(points),
            "avg_points": sum(points) / total,
            "imported_at": self.imported_at,
            "source": self.source_file_path,
        }

    def print_summary(self):
        """Print summary statistics."""
        summary = self.get_summary()
        print("\n=== Employee List Summary ===")
        print(f"Source file: {summary['source']}")
        print(f"Imported at: {summary['imported_at']:%Y-%m-%d %H:%M:%S}")
        print(f"Total employees: {summary['total']}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept in summary["departments"]:
            print(f"  Dept {dept['code']}: {dept['headcount']} ({dept['ratio'] * 100:.2f}%)")
        print(
            "Participation points - max: {}, min: {}, average: {:.2f}".format(
                summary["max_points"], summary["min_points"], summary["avg_points"]
            )
        )

    def preview(self, descending=False, limit=10):
        """Top records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id):
        """Precise employee query by employee ID. Returns None if not found."""
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None

    @staticmethod
    def print_table(records):
        """Print employees in a table."""
        if not records:
            print("No records to display.")
            return
        print(f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<8}{'Points':<8}{'Tenure(m)':<10}")
        for index, emp in enumerate(records, start=1):
            print(
                f"{index:<5}{emp['name']:<16}{emp['employee_id']:<14}"
                f"{EmployeeManager.department_of(emp):<8}{emp['score']:<8}{emp['tenure']:<10}"
            )
