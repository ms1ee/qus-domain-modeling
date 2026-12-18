"""Employee list import, statistics, preview and query."""

from utils.file_utils import FileUtils

DELIMITERS = (",", "\t", ";", "|")
HEADER_KEYWORDS = {
    "name", "employee_id", "employee id", "id", "score", "points", "tenure", "months",
    "姓名", "工号", "员工编号", "积分", "工龄",
}
EXPECTED_FIELD_COUNT = 4


class EmployeeImportError(Exception):
    """Raised with a Chinese message when the employee list cannot be imported."""


def get_department(employee_id):
    """Department is parsed from the first 2 characters of the employee ID."""
    return str(employee_id)[:2]


def split_fields(line):
    """Split a line into fields using the first delimiter found in the line."""
    for delimiter in DELIMITERS:
        if delimiter in line:
            return [field.strip() for field in line.split(delimiter)]
    return [line.strip()]


def format_record(employee):
    """Return a one-line textual representation of an employee record."""
    return (
        f"{employee['name']} | ID: {employee['employee_id']} | "
        f"Dept: {get_department(employee['employee_id'])} | "
        f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
    )


class EmployeeManager:
    """Manages the employee list used by the lottery."""

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    @property
    def employees(self):
        """Return a shallow copy of the loaded employee list."""
        return list(self._employees)

    def import_from_file(self, path):
        """Import employees from a CSV/text file.

        Each line must contain: name, employee ID, participation points (integer),
        length of employment in months (integer). Raises EmployeeImportError with a
        Chinese message on any failure.
        """
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError("导入失败：文件不存在，请检查文件路径。")
        except (OSError, ValueError):
            raise EmployeeImportError("导入失败：无法读取文件，请确认文件为文本格式（UTF-8 或 GBK）。")

        employees = self.parse_lines(lines)
        self._employees = employees
        return list(employees)

    def parse_lines(self, lines):
        """Parse raw text lines into employee dictionaries."""
        data_lines = [
            (line_no, line.strip())
            for line_no, line in enumerate(lines, start=1)
            if line.strip()
        ]
        if not data_lines:
            raise EmployeeImportError("导入失败：文件为空或没有有效数据。")

        first_line_no, first_line = data_lines[0]
        first_fields = split_fields(first_line)
        if self._is_header(first_fields):
            data_lines = data_lines[1:]
        if not data_lines:
            raise EmployeeImportError("导入失败：文件中没有员工数据。")

        records = []
        seen_ids = set()
        for line_no, line in data_lines:
            employee = self._parse_line(split_fields(line), line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行的员工编号 {employee['employee_id']} 重复。"
                )
            seen_ids.add(employee["employee_id"])
            records.append(employee)
        return records

    @staticmethod
    def _is_header(fields):
        return any(field.strip().lower() in HEADER_KEYWORDS for field in fields)

    @staticmethod
    def _parse_line(fields, line_no):
        if len(fields) != EXPECTED_FIELD_COUNT:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行格式错误，每行必须包含{EXPECTED_FIELD_COUNT}个字段"
                f"（姓名、员工编号、参与积分、工龄月数），当前为{len(fields)}个字段。"
            )

        name, employee_id, points_text, tenure_text = fields

        if not name:
            raise EmployeeImportError(f"导入失败：第{line_no}行缺少姓名。")
        if not employee_id:
            raise EmployeeImportError(f"导入失败：第{line_no}行缺少员工编号。")
        if len(employee_id) < 2 or not employee_id[:2].isdigit() or not employee_id.isalnum():
            raise EmployeeImportError(
                f"导入失败：第{line_no}行员工编号格式错误（前两位须为数字，且仅包含字母和数字）。"
            )
        if not points_text:
            raise EmployeeImportError(f"导入失败：第{line_no}行缺少参与积分。")
        if not tenure_text:
            raise EmployeeImportError(f"导入失败：第{line_no}行缺少工龄（月）。")

        try:
            points = int(points_text)
        except ValueError:
            raise EmployeeImportError(f"导入失败：第{line_no}行参与积分必须为整数。")
        if points < 0:
            raise EmployeeImportError(f"导入失败：第{line_no}行参与积分必须为非负整数。")

        try:
            tenure = int(tenure_text)
        except ValueError:
            raise EmployeeImportError(f"导入失败：第{line_no}行工龄（月）必须为整数。")
        if tenure < 0:
            raise EmployeeImportError(f"导入失败：第{line_no}行工龄（月）必须为非负整数。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    def get_statistics(self):
        """Return summary statistics for the loaded employees."""
        employees = self._employees
        if not employees:
            return None

        department_counts = {}
        for employee in employees:
            department = get_department(employee["employee_id"])
            department_counts[department] = department_counts.get(department, 0) + 1

        total = len(employees)
        scores = [employee["score"] for employee in employees]
        return {
            "total": total,
            "department_counts": dict(sorted(department_counts.items())),
            "department_ratios": {
                dept: count / total for dept, count in sorted(department_counts.items())
            },
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self):
        """Return the statistics summary as a list of text lines."""
        stats = self.get_statistics()
        if stats is None:
            return ["No employee data loaded."]

        lines = [
            f"Total employees: {stats['total']}",
            "Department headcount ratios (department = first 2 digits of employee ID):",
        ]
        for department, count in stats["department_counts"].items():
            ratio = stats["department_ratios"][department]
            lines.append(f"  Dept {department}: {count} ({ratio:.2%})")
        lines += [
            "Participation points distribution:",
            f"  Maximum: {stats['score_max']}",
            f"  Minimum: {stats['score_min']}",
            f"  Average: {stats['score_avg']:.2f}",
        ]
        return lines

    def preview(self, order="desc", limit=10):
        """Return up to `limit` records sorted by length of employment.

        order: "asc" (ascending) or "desc" (descending).
        """
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(
            self._employees,
            key=lambda employee: employee["tenure"],
            reverse=(order == "desc"),
        )
        return ordered[:limit]

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return employee
        return None
