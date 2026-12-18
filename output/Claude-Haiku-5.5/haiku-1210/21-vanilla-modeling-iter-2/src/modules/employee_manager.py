"""Employee list import, summary statistics, preview and query."""

from collections import Counter
from datetime import datetime

from modules.models import Employee
from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee file is missing fields or is malformed."""


HEADER_KEYWORDS = ("name", "employee", "id", "points", "tenure", "month",
                   "姓名", "工号", "编号", "积分", "月")


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.file_utils = FileUtils()
        self.employees: list[Employee] = []
        self.source_file: str | None = None
        self.imported_at: datetime | None = None

    # ----------------------------------------------------------------- import
    def import_file(self, path: str) -> int:
        """Import an employee file. Returns the number of records imported."""
        try:
            lines = self.file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"错误：文件不存在：{path}")
        except OSError as exc:
            raise EmployeeImportError(f"错误：无法读取文件：{exc}")

        employees = self.parse_lines(lines)
        if not employees:
            raise EmployeeImportError("错误：文件中没有有效的员工记录。")

        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return len(employees)

    def parse_lines(self, lines: list[str]) -> list[Employee]:
        """Parse text lines into Employee records; raises EmployeeImportError on problems."""
        employees: list[Employee] = []
        seen_ids: set[str] = set()
        first_content_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue

            fields = self._split_fields(line)

            if first_content_line:
                first_content_line = False
                if self._is_header(fields):
                    continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"错误：第{line_no}行格式不正确，必须包含4个字段"
                    f"（姓名、员工编号、参与积分、在职月数），当前为{len(fields)}个字段。"
                )

            name, employee_id, points_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"错误：第{line_no}行缺少姓名字段。")
            if not employee_id:
                raise EmployeeImportError(f"错误：第{line_no}行缺少员工编号字段。")
            if not points_text:
                raise EmployeeImportError(f"错误：第{line_no}行缺少参与积分字段。")
            if not tenure_text:
                raise EmployeeImportError(f"错误：第{line_no}行缺少在职月数字段。")
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"错误：第{line_no}行员工编号格式不正确，前两位必须为数字（部门代码）。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"错误：第{line_no}行员工编号重复：{employee_id}。")

            points = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "在职月数")

            seen_ids.add(employee_id)
            employees.append(Employee(name, employee_id, points, tenure))

        return employees

    @staticmethod
    def _split_fields(line: str) -> list[str]:
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _is_int(text: str) -> bool:
        try:
            int(text)
            return True
        except ValueError:
            return False

    def _is_header(self, fields: list[str]) -> bool:
        if len(fields) < 3 or self._is_int(fields[2]):
            return False
        joined = " ".join(fields).lower()
        return any(keyword in joined for keyword in HEADER_KEYWORDS)

    @staticmethod
    def _parse_non_negative_int(text: str, line_no: int, field_name: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(f"错误：第{line_no}行的{field_name}必须为整数，当前为“{text}”。")
        if value < 0:
            raise EmployeeImportError(f"错误：第{line_no}行的{field_name}不能为负数。")
        return value

    # ---------------------------------------------------------------- summary
    def get_summary(self) -> dict:
        """Return summary statistics for the loaded employee list."""
        total = len(self.employees)
        counts = Counter(e.department for e in self.employees)
        department_rows = [
            {"department": code, "headcount": count, "ratio": (count / total) if total else 0.0}
            for code, count in sorted(counts.items())
        ]
        points = [e.participation_points for e in self.employees]
        points_stats = {
            "max": max(points) if points else 0,
            "min": min(points) if points else 0,
            "avg": (sum(points) / total) if total else 0.0,
        }
        return {
            "total": total,
            "departments": department_rows,
            "points": points_stats,
        }

    def print_summary(self):
        if not self.employees:
            print("No employee data loaded.")
            return
        summary = self.get_summary()
        print(f"Total number of people: {summary['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for row in summary["departments"]:
            print(f"  Department {row['department']}: {row['headcount']} person(s), "
                  f"{row['ratio'] * 100:.2f}%")
        points = summary["points"]
        print("Participation points distribution:")
        print(f"  Maximum: {points['max']}")
        print(f"  Minimum: {points['min']}")
        print(f"  Average: {points['avg']:.2f}")

    # ---------------------------------------------------------- preview/query
    def get_preview(self, order: str = "desc") -> list[Employee]:
        """Top 10 records sorted by length of employment ('asc' or 'desc')."""
        reverse = order != "asc"
        ordered = sorted(self.employees, key=lambda e: e.length_of_employment, reverse=reverse)
        return ordered[:self.PREVIEW_SIZE]

    def print_preview(self, order: str = "desc"):
        if not self.employees:
            print("No employee data loaded.")
            return
        label = "ascending" if order == "asc" else "descending"
        print(f"Top {self.PREVIEW_SIZE} records by length of employment ({label}):")
        for idx, emp in enumerate(self.get_preview(order), start=1):
            print(self._format_employee(idx, emp))

    def find_by_id(self, employee_id: str) -> Employee | None:
        target = employee_id.strip()
        for emp in self.employees:
            if emp.employee_id == target:
                return emp
        return None

    def print_query(self, employee_id: str):
        if not self.employees:
            print("No employee data loaded.")
            return
        emp = self.find_by_id(employee_id)
        if emp is None:
            print(f"No employee found with ID: {employee_id.strip()}")
            return
        print(f"Name: {emp.name}")
        print(f"Employee ID: {emp.employee_id}")
        print(f"Department: {emp.department}")
        print(f"Participation points: {emp.participation_points}")
        print(f"Length of employment: {emp.length_of_employment} month(s)")

    @staticmethod
    def _format_employee(idx: int, emp: Employee) -> str:
        return (f"  {idx}. {emp.name} | ID: {emp.employee_id} | Dept: {emp.department} | "
                f"Points: {emp.participation_points} | Tenure: {emp.length_of_employment} months")
