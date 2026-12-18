"""Employee list import, summary statistics, preview and query."""

from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported. The message is in Chinese."""


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10
    FIELD_LABELS = ("姓名", "工号", "参与积分", "工龄（月）")

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._employees = []
        self._source_file_path = None
        self._imported_at = None

    @property
    def employees(self):
        return list(self._employees)

    @property
    def source_file_path(self):
        return self._source_file_path

    @property
    def imported_at(self):
        return self._imported_at

    def has_employees(self):
        return bool(self._employees)

    def import_file(self, path):
        """Import an employee file. On failure raises EmployeeImportError and keeps the old data."""
        try:
            lines = self._file_utils.read_text_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}")
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"文件读取失败：{exc}")

        employees = self.parse_lines(lines)
        self._employees = employees
        self._source_file_path = path
        self._imported_at = datetime.now()
        return self.employees

    def parse_lines(self, lines):
        """Parse text lines into employee dicts."""
        employees = []
        first_line = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff")
            if not line:
                continue
            fields = self._split_fields(line)
            if first_line:
                first_line = False
                # Optional header row: 4 fields whose points and tenure are not integers.
                if len(fields) == 4 and not self._is_int(fields[2]) and not self._is_int(fields[3]):
                    continue
            employees.append(self._parse_record(fields, line_no))

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    def _split_fields(self, line):
        line = line.replace("，", ",")
        if "\t" in line:
            parts = line.split("\t")
        elif "," in line:
            parts = line.split(",")
        else:
            parts = [line]
        return [part.strip() for part in parts]

    def _parse_record(self, fields, line_no):
        if len(fields) != 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：每行必须包含4个字段（姓名、工号、参与积分、工龄（月）），"
                f"实际为{len(fields)}个字段。"
            )
        for label, value in zip(self.FIELD_LABELS, fields):
            if not value:
                raise EmployeeImportError(f"第{line_no}行字段缺失：{label}不能为空。")

        name, employee_id, points_text, tenure_text = fields

        if len(employee_id) < 2:
            raise EmployeeImportError(f"第{line_no}行工号格式错误：工号长度至少为2位，无法解析部门代码。")

        try:
            points = int(points_text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行参与积分格式错误：'{points_text}' 不是整数。")
        if points < 0:
            raise EmployeeImportError(f"第{line_no}行参与积分格式错误：积分不能为负数。")

        try:
            tenure = int(tenure_text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行工龄格式错误：'{tenure_text}' 不是整数。")
        if tenure < 0:
            raise EmployeeImportError(f"第{line_no}行工龄格式错误：工龄不能为负数。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    @staticmethod
    def _is_int(text):
        try:
            int(text)
            return True
        except ValueError:
            return False

    @staticmethod
    def department_of(employee):
        """Department code parsed from the first 2 digits of the employee ID."""
        return employee["employee_id"][:2]

    def get_summary(self):
        """Return summary statistics, or None if no employees are loaded."""
        if not self._employees:
            return None
        total = len(self._employees)
        counts = {}
        for employee in self._employees:
            code = self.department_of(employee)
            counts[code] = counts.get(code, 0) + 1
        departments = [
            {"code": code, "headcount": counts[code], "ratio": counts[code] / total}
            for code in sorted(counts)
        ]
        points = [employee["score"] for employee in self._employees]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(points),
            "min_points": min(points),
            "average_points": sum(points) / total,
        }

    def summary_lines(self):
        summary = self.get_summary()
        if summary is None:
            return ["No employee list has been imported."]
        lines = [
            "=== Import Summary ===",
            f"Source file: {self._source_file_path}",
            f"Imported at: {self._imported_at:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {summary['total']}",
            "",
            "Department headcount ratios:",
        ]
        for dept in summary["departments"]:
            lines.append(
                f"  Department {dept['code']}: {dept['headcount']} "
                f"({dept['ratio'] * 100:.2f}%)"
            )
        lines.extend([
            "",
            "Participation points distribution:",
            f"  Maximum: {summary['max_points']}",
            f"  Minimum: {summary['min_points']}",
            f"  Average: {summary['average_points']:.2f}",
        ])
        return lines

    def preview(self, descending=True):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = employee_id.strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return employee
        return None

    def format_employee_table(self, records):
        """Format employee records as a text table."""
        lines = [
            f"{'No.':>4}  {'Name':<12}  {'Employee ID':<12}  {'Dept':<5}  {'Points':>7}  {'Tenure(m)':>9}"
        ]
        for index, employee in enumerate(records, start=1):
            lines.append(
                f"{index:>4}  {employee['name']:<12}  {employee['employee_id']:<12}  "
                f"{self.department_of(employee):<5}  {employee['score']:>7}  {employee['tenure']:>9}"
            )
        return lines
