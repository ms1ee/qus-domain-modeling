"""Employee list import, statistics, preview and query."""

import os
from dataclasses import dataclass
from datetime import datetime

HEADER_KEYWORDS = {
    "name",
    "姓名",
    "employee_id",
    "employeeid",
    "工号",
    "员工编号",
    "participation_points",
    "积分",
    "参与积分",
    "tenure",
    "工龄",
    "入职月数",
    "length_of_employment",
}
DELIMITERS = (",", "\t", ";", "，", "；")
PREVIEW_SIZE = 10
FIELD_COUNT = 4


class EmployeeImportError(Exception):
    """Raised when the employee list file cannot be imported."""


@dataclass
class Employee:
    """A single employee record."""

    name: str
    employee_id: str
    participation_points: int
    length_of_employment_months: int

    @property
    def department_code(self):
        """Department code parsed from the first two digits of the employee ID."""
        return self.employee_id[:2]

    def to_engine_dict(self):
        """Convert to the dict format expected by LotteryEngine."""
        return {
            "name": self.name,
            "employee_id": self.employee_id,
            "score": self.participation_points,
            "tenure": self.length_of_employment_months,
        }


class EmployeeList:
    """Holds an imported employee list and provides statistics and queries."""

    def __init__(self):
        self.source_file_path = None
        self.imported_at = None
        self.employees = []
        self.total_count = 0
        self.max_participation_points = 0
        self.min_participation_points = 0
        self.average_participation_points = 0.0

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import an employee list from a CSV/text file.

        File format: name, employee ID, participation points (integer),
        length of employment in months (integer). A header line is optional.
        Returns the number of imported employees. Raises EmployeeImportError on failure.
        """
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except UnicodeDecodeError:
            raise EmployeeImportError("文件编码错误，请使用 UTF-8 编码保存名单文件。")
        except OSError as error:
            raise EmployeeImportError(f"无法读取文件：{error}")

        employees = self._parse_lines(lines)
        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")

        self.employees = employees
        self.source_file_path = os.path.abspath(path)
        self.imported_at = datetime.now()
        self._update_statistics()
        return self.total_count

    def _parse_lines(self, lines):
        records = []
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_record:
                first_record = False
                if self._is_header(fields):
                    continue

            if len(fields) < FIELD_COUNT:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段缺失，应包含姓名、工号、参与积分、工龄（月）四个字段。"
                )
            if len(fields) > FIELD_COUNT:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段数量超过 {FIELD_COUNT} 个。"
                )
            if any(field == "" for field in fields):
                raise EmployeeImportError(f"第{line_no}行存在缺失字段，请补全后重新导入。")

            name, employee_id, points_text, tenure_text = fields
            self._validate_employee_id(employee_id, line_no)
            points = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄（月）")
            records.append(Employee(name, employee_id, points, tenure))
        return records

    @staticmethod
    def _split_fields(line):
        for delimiter in DELIMITERS:
            if delimiter in line:
                return [field.strip() for field in line.split(delimiter)]
        return line.split()

    @staticmethod
    def _is_header(fields):
        return any(field.strip().lower() in HEADER_KEYWORDS for field in fields)

    @staticmethod
    def _validate_employee_id(employee_id, line_no):
        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeImportError(
                f"第{line_no}行工号格式错误：工号前两位应为数字（部门代码）。"
            )

    @staticmethod
    def _parse_non_negative_int(text, line_no, label):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行{label}必须为整数，当前值：{text}")
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行{label}不能为负数。")
        return value

    # -------------------------------------------------------------- statistics
    def _update_statistics(self):
        count = len(self.employees)
        points = [employee.participation_points for employee in self.employees]
        self.total_count = count
        self.max_participation_points = max(points)
        self.min_participation_points = min(points)
        self.average_participation_points = sum(points) / count

    def get_department_distribution(self):
        """Return {department_code: (headcount, ratio)} sorted by department code."""
        counts = {}
        for employee in self.employees:
            counts[employee.department_code] = counts.get(employee.department_code, 0) + 1
        total = self.total_count or 1
        return {
            code: (counts[code], counts[code] / total)
            for code in sorted(counts)
        }

    def format_summary(self):
        """Return the import summary statistics as a Chinese text block."""
        if not self.employees:
            return "名单为空。"
        lines = [
            "========== 名单统计 ==========",
            f"总人数：{self.total_count}",
            "部门人数占比（部门代码取工号前两位）：",
        ]
        for code, (headcount, ratio) in self.get_department_distribution().items():
            lines.append(f"  部门 {code}：{headcount} 人（{ratio * 100:.2f}%）")
        lines.append(
            "参与积分分布："
            f"最高 {self.max_participation_points}，"
            f"最低 {self.min_participation_points}，"
            f"平均 {self.average_participation_points:.2f}"
        )
        lines.append("=" * 30)
        return "\n".join(lines)

    # ------------------------------------------------------------ preview/query
    def preview(self, descending=True, size=PREVIEW_SIZE):
        """Return up to `size` employees sorted by length of employment."""
        ordered = sorted(
            self.employees,
            key=lambda employee: employee.length_of_employment_months,
            reverse=descending,
        )
        return ordered[:size]

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = (employee_id or "").strip()
        for employee in self.employees:
            if employee.employee_id == target:
                return employee
        return None

    def to_engine_dicts(self):
        """Return all employees in the dict format used by LotteryEngine."""
        return [employee.to_engine_dict() for employee in self.employees]
