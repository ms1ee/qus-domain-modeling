"""Employee list import, statistics, preview and query."""

import csv

from utils.file_utils import FileUtils


PREVIEW_SIZE = 10


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported (message is in Chinese for the user)."""


class EmployeeManager:
    """Manages the imported employee list.

    Each employee is a dict with keys: "name", "employee_id", "score" (participation points),
    "tenure" (length of employment in months).
    """

    HEADER_NAMES = ("name", "姓名")

    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []
        self.source_file_name = None
        self.imported_at = None

    # ------------------------------------------------------------------ import
    def import_from_file(self, path):
        """Import employees from a CSV/text file.

        Expected fields per line: name, employee ID, participation points (integer),
        length of employment in months (integer). Fields may be separated by commas or tabs.
        Raises EmployeeImportError with a Chinese message on any problem.
        """
        try:
            lines = self.file_utils.read_text_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError("文件不存在：{}".format(path))
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError("无法读取文件：{}".format(exc))

        employees = []
        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue
            fields = self._split_fields(line, line_no)
            if line_no == 1 and self._is_header(fields):
                continue
            employees.append(self._parse_record(fields, line_no))

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")

        self.employees = employees
        self.source_file_name = path
        self.imported_at = self.file_utils.now()
        return employees

    def _split_fields(self, line, line_no):
        delimiter = "\t" if "\t" in line else ","
        try:
            fields = next(csv.reader([line], delimiter=delimiter))
        except (csv.Error, StopIteration):
            raise EmployeeImportError("第{}行格式不正确。".format(line_no))
        return [field.strip() for field in fields]

    def _is_header(self, fields):
        return bool(fields) and fields[0].strip().lower() in self.HEADER_NAMES

    def _parse_record(self, fields, line_no):
        if len(fields) < 4:
            raise EmployeeImportError(
                "第{}行缺少必要字段（需包含：姓名、员工编号、参与积分、工龄）。".format(line_no))
        if len(fields) > 4:
            raise EmployeeImportError(
                "第{}行格式不正确：字段数量超过4个。".format(line_no))

        name, employee_id, points_text, tenure_text = fields
        labels = (("姓名", name), ("员工编号", employee_id),
                  ("参与积分", points_text), ("工龄", tenure_text))
        for label, value in labels:
            if not value:
                raise EmployeeImportError("第{}行缺少字段：{}。".format(line_no, label))

        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeImportError(
                "第{}行员工编号格式不正确：前两位必须为数字。".format(line_no))

        points = self._parse_int(points_text, "参与积分", line_no)
        tenure = self._parse_int(tenure_text, "工龄（月）", line_no)
        if tenure < 0:
            raise EmployeeImportError("第{}行工龄不能为负数。".format(line_no))

        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_int(text, label, line_no):
        try:
            return int(text)
        except ValueError:
            raise EmployeeImportError("第{}行{}必须为整数。".format(line_no, label))

    # ------------------------------------------------------------- statistics
    @staticmethod
    def department_code(employee_id):
        return employee_id[:2]

    def get_statistics(self, employees=None):
        employees = self.employees if employees is None else employees
        total = len(employees)

        counts = {}
        for employee in employees:
            code = self.department_code(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        departments = [
            {"code": code, "headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        ]

        points = None
        if total:
            scores = [employee["score"] for employee in employees]
            points = {
                "max": max(scores),
                "min": min(scores),
                "avg": sum(scores) / total,
            }
        return {"total": total, "departments": departments, "points": points}

    def print_statistics(self, employees=None):
        stats = self.get_statistics(employees)
        print("\n--- Employee List Statistics ---")
        print("Total number of people: {}".format(stats["total"]))
        if stats["total"] == 0:
            print("No employee data available.")
            return
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for dept in stats["departments"]:
            print("  Dept {}: {} person(s), ratio {:.2%}".format(
                dept["code"], dept["headcount"], dept["ratio"]))
        points = stats["points"]
        print("Participation points: max {}, min {}, average {:.2f}".format(
            points["max"], points["min"], points["avg"]))
        print("")

    # ---------------------------------------------------------- preview/query
    def preview(self, employees=None, descending=False):
        employees = self.employees if employees is None else employees
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:PREVIEW_SIZE]

    @staticmethod
    def find_by_id(employees, employee_id):
        target = employee_id.strip()
        for employee in employees:
            if employee["employee_id"] == target:
                return employee
        return None

    def print_records(self, records, title):
        print("\n--- {} ---".format(title))
        if not records:
            print("No records to display.")
            return
        print("{:<4} {:<16} {:<12} {:<6} {:>8} {:>12}".format(
            "No.", "Name", "Employee ID", "Dept", "Points", "Tenure(mo)"))
        for index, employee in enumerate(records, start=1):
            print("{:<4} {:<16} {:<12} {:<6} {:>8} {:>12}".format(
                index, employee["name"], employee["employee_id"],
                self.department_code(employee["employee_id"]),
                employee["score"], employee["tenure"]))
        print("")
