"""Employee list management: import, statistics, preview and query."""
import csv
import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list file cannot be imported."""


HEADER_NAMES = ("name", "姓名")


def get_department_code(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


def _is_int(text):
    try:
        int(text.strip())
        return True
    except ValueError:
        return False


def _split_fields(line):
    if "," in line:
        row = next(csv.reader([line]))
    elif "\t" in line:
        row = line.split("\t")
    else:
        row = line.split()
    return [field.strip() for field in row]


def _import_error(message):
    return EmployeeImportError("导入失败：" + message + "导入已终止。")


class EmployeeList:
    """Holds the imported employee records and related statistics."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self.source_file_name = ""
        self.imported_at = None
        self.employees = []

    @property
    def total_count(self):
        return len(self.employees)

    def import_file(self, file_path):
        """Import a CSV/text employee file. Returns the number of imported employees.

        Raises EmployeeImportError (with a Chinese message) on format problems.
        """
        lines = self._file_utils.read_text_lines(file_path)
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file_name = os.path.basename(file_path)
        self.imported_at = datetime.now()
        return self.total_count

    @staticmethod
    def parse_lines(lines):
        """Parse text lines into employee dicts."""
        employees = []
        seen_ids = set()
        first_row_checked = False
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue
            fields = _split_fields(line)
            while len(fields) > 4 and fields[-1] == "":
                fields.pop()
            if not first_row_checked:
                first_row_checked = True
                if fields and fields[0].lower() in HEADER_NAMES and (
                    len(fields) < 3 or not _is_int(fields[2])
                ):
                    continue
            if len(fields) < 4 or any(field == "" for field in fields[:4]):
                raise _import_error(
                    "第" + str(line_no) + "行缺少必填字段（姓名、员工编号、参与积分、在职月数）。"
                )
            if len(fields) > 4:
                raise _import_error("第" + str(line_no) + "行字段数量过多，格式错误。")
            name, employee_id, points_text, tenure_text = fields
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise _import_error(
                    "第" + str(line_no) + "行员工编号格式错误（前两位应为数字部门代码）。"
                )
            if not _is_int(points_text):
                raise _import_error("第" + str(line_no) + "行参与积分必须为整数。")
            if not _is_int(tenure_text):
                raise _import_error("第" + str(line_no) + "行在职月数必须为整数。")
            points = int(points_text)
            tenure = int(tenure_text)
            if points < 0:
                raise _import_error("第" + str(line_no) + "行参与积分不能为负数。")
            if tenure < 0:
                raise _import_error("第" + str(line_no) + "行在职月数不能为负数。")
            if employee_id in seen_ids:
                raise _import_error("第" + str(line_no) + "行员工编号重复：" + employee_id + "。")
            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })
        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录，导入已终止。")
        return employees

    def department_statistics(self):
        """Headcount and headcount ratio per department."""
        counts = Counter(get_department_code(e["employee_id"]) for e in self.employees)
        total = self.total_count
        return [
            {
                "code": code,
                "headcount": counts[code],
                "ratio": counts[code] / total if total else 0.0,
            }
            for code in sorted(counts)
        ]

    def points_statistics(self):
        """Maximum, minimum and average participation points."""
        points = [e["score"] for e in self.employees]
        if not points:
            return {"max": 0, "min": 0, "average": 0.0}
        return {
            "max": max(points),
            "min": min(points),
            "average": round(sum(points) / len(points), 2),
        }

    def summary(self):
        return {
            "total": self.total_count,
            "departments": self.department_statistics(),
            "points": self.points_statistics(),
        }

    def format_summary(self):
        if not self.employees:
            return "No employee data loaded."
        data = self.summary()
        imported = self.imported_at.strftime("%Y-%m-%d %H:%M:%S") if self.imported_at else "-"
        lines = [
            "=== Employee List Summary ===",
            "Source file: " + self.source_file_name,
            "Imported at: " + imported,
            "Total employees: " + str(data["total"]),
            "",
            "Department headcount ratios:",
        ]
        for dept in data["departments"]:
            lines.append(
                "  Dept {0}: {1} ({2:.2f}%)".format(dept["code"], dept["headcount"], dept["ratio"] * 100)
            )
        points = data["points"]
        lines.extend([
            "",
            "Participation points:",
            "  Maximum: " + str(points["max"]),
            "  Minimum: " + str(points["min"]),
            "  Average: {0:.2f}".format(points["average"]),
        ])
        return "\n".join(lines)

    def preview(self, descending=True, limit=10):
        """Top records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id):
        """Exact employee ID lookup. Returns the employee dict or None."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None


def format_records(records):
    """Format employee records as a plain text table."""
    if not records:
        return "No records to display."
    header = "{0:>4}  {1:<12} {2:<14} {3:<6} {4:>8} {5:>10}".format(
        "No.", "Name", "Employee ID", "Dept", "Points", "Tenure(m)"
    )
    lines = [header, "-" * len(header)]
    for index, employee in enumerate(records, start=1):
        lines.append("{0:>4}  {1:<12} {2:<14} {3:<6} {4:>8} {5:>10}".format(
            index,
            employee["name"],
            employee["employee_id"],
            get_department_code(employee["employee_id"]),
            employee["score"],
            employee["tenure"],
        ))
    return "\n".join(lines)
