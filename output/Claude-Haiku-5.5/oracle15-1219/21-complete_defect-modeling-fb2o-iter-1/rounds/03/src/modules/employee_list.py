"""Employee list import, summary statistics, preview and query."""
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported."""


HEADER_NAMES = {
    "name", "姓名", "employee_id", "employee id", "employeeid", "工号",
    "员工编号", "id", "points", "参与积分", "积分", "tenure", "司龄", "工龄",
}


def department_code(employee_id):
    """Department is parsed from the first 2 digits of the employee ID."""
    return employee_id[:2]


def _split_fields(line):
    if "," in line:
        parts = line.split(",")
    elif "\t" in line:
        parts = line.split("\t")
    else:
        parts = line.split()
    return [part.strip() for part in parts]


def parse_employee_lines(lines):
    """Parse text lines into a list of employee dicts. Raises EmployeeImportError on problems."""
    employees = []
    seen_ids = set()
    first_record = True
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip().lstrip("\ufeff").strip()
        if not line or line.startswith("#"):
            continue
        fields = _split_fields(line)
        if first_record:
            first_record = False
            if any(field.lower() in HEADER_NAMES for field in fields):
                continue
        if len(fields) < 4 or not all(fields[:4]):
            raise EmployeeImportError(
                f"第{line_no}行数据缺失：每条记录必须包含姓名、员工编号、参与积分、司龄（月）四个字段"
            )
        if len(fields) > 4:
            raise EmployeeImportError(f"第{line_no}行格式错误：字段数量超过4个")
        name, employee_id, points_text, tenure_text = fields
        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeImportError(f"第{line_no}行员工编号格式错误：前两位必须为数字")
        try:
            points = int(points_text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行参与积分必须为整数") from None
        if points < 0:
            raise EmployeeImportError(f"第{line_no}行参与积分不能为负数")
        try:
            tenure = int(tenure_text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行司龄（月）必须为整数") from None
        if tenure < 0:
            raise EmployeeImportError(f"第{line_no}行司龄（月）不能为负数")
        if employee_id in seen_ids:
            raise EmployeeImportError(f"第{line_no}行员工编号重复：{employee_id}")
        seen_ids.add(employee_id)
        employees.append({
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        })
    if not employees:
        raise EmployeeImportError("文件中没有有效的员工记录")
    return employees


class EmployeeList:
    """Holds an imported employee list."""

    def __init__(self):
        self.source_file = None
        self.imported_at = None
        self.employees = []
        self._file_utils = FileUtils()

    def import_file(self, path):
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, ValueError) as error:
            raise EmployeeImportError(str(error)) from None
        employees = parse_employee_lines(lines)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return employees


def summarize(employees):
    """Compute import summary statistics."""
    total = len(employees)
    if total == 0:
        return {
            "total_people": 0, "max_points": 0, "min_points": 0,
            "average_points": 0.0, "departments": [],
        }
    scores = [emp["score"] for emp in employees]
    counts = Counter(department_code(emp["employee_id"]) for emp in employees)
    departments = [
        {"code": code, "headcount": counts[code], "headcount_ratio": counts[code] / total}
        for code in sorted(counts)
    ]
    return {
        "total_people": total,
        "max_points": max(scores),
        "min_points": min(scores),
        "average_points": sum(scores) / total,
        "departments": departments,
    }


def format_summary(employees):
    """Return a printable summary of the employee list."""
    summary = summarize(employees)
    lines = [
        "=== Import Summary ===",
        f"Total people: {summary['total_people']}",
        "Department headcount ratios:",
    ]
    for dept in summary["departments"]:
        lines.append(f"  {dept['code']}: {dept['headcount']} ({dept['headcount_ratio'] * 100:.2f}%)")
    lines.append("Participation points:")
    lines.append(f"  Maximum: {summary['max_points']}")
    lines.append(f"  Minimum: {summary['min_points']}")
    lines.append(f"  Average: {summary['average_points']:.2f}")
    return "\n".join(lines)


def preview_by_tenure(employees, ascending=True, limit=10):
    """Return up to `limit` records sorted by length of employment."""
    ordered = sorted(employees, key=lambda emp: emp["tenure"], reverse=not ascending)
    return ordered[:limit]


def find_by_id(employees, employee_id):
    """Return the employee with the exact employee ID, or None."""
    target = employee_id.strip()
    for emp in employees:
        if emp["employee_id"] == target:
            return emp
    return None
