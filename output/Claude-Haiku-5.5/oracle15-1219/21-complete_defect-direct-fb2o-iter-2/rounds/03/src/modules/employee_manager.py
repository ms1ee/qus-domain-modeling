"""Employee list import, statistics, preview and query."""

import re

from utils.file_utils import FileUtils


FIELD_SPLIT_PATTERN = re.compile(r"[,\t;\uff0c\uff1b]")
INTEGER_PATTERN = re.compile(r"-?\d+")


class EmployeeImportError(Exception):
    """Raised when an employee file cannot be imported. The message is shown to the user."""


def department_of(employee_id: str) -> str:
    """Department code is the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeManager:
    """Manages the employee list loaded from CSV/text files."""

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_from_file(self, path: str) -> int:
        """Import employees from a CSV/text file.

        Each record: name, employee ID, participation points (integer),
        length of employment in months (integer). Fields may be separated by
        comma, tab or semicolon. A header line is skipped automatically.
        Returns the number of imported employees. On any error an
        EmployeeImportError with a Chinese message is raised and the existing
        list is left unchanged.
        """
        path = path.strip().strip('"').strip("'")
        if not self._file_utils.file_exists(path):
            raise EmployeeImportError(f"文件不存在：{path}，导入已终止。")
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"文件读取失败：{exc}，导入已终止。")

        employees = []
        seen_ids = set()
        is_first_record = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            if is_first_record:
                is_first_record = False
                if self._is_header(line):
                    continue
            employee = self._parse_line(line, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行：员工编号 {employee['employee_id']} 重复，导入已终止。"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")

        self.employees = employees
        return len(employees)

    @staticmethod
    def _is_header(line: str) -> bool:
        lower = line.lower()
        has_name = "name" in lower or "姓名" in line
        has_id = "id" in lower or "编号" in line
        return has_name and has_id

    def _parse_line(self, line: str, line_no: int) -> dict:
        fields = [field.strip() for field in FIELD_SPLIT_PATTERN.split(line)]
        if len(fields) < 4:
            raise EmployeeImportError(
                f"第{line_no}行：字段缺失（需要4个字段：姓名、员工编号、参与积分、工龄月数），导入已终止。"
            )
        if len(fields) > 4:
            raise EmployeeImportError(
                f"第{line_no}行：字段数量错误（应为4个字段），导入已终止。"
            )
        name, employee_id, score_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"第{line_no}行：姓名字段缺失，导入已终止。")
        if not employee_id:
            raise EmployeeImportError(f"第{line_no}行：员工编号字段缺失，导入已终止。")
        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeImportError(
                f"第{line_no}行：员工编号格式错误（编号前两位应为数字），导入已终止。"
            )
        if not score_text:
            raise EmployeeImportError(f"第{line_no}行：参与积分字段缺失，导入已终止。")
        if not tenure_text:
            raise EmployeeImportError(f"第{line_no}行：工龄月数字段缺失，导入已终止。")
        score = self._parse_non_negative_int(score_text, "参与积分", line_no)
        tenure = self._parse_non_negative_int(tenure_text, "工龄月数", line_no)
        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_non_negative_int(text: str, field_name: str, line_no: int) -> int:
        if not INTEGER_PATTERN.fullmatch(text):
            raise EmployeeImportError(
                f"第{line_no}行：{field_name}必须为整数，当前值为“{text}”，导入已终止。"
            )
        value = int(text)
        if value < 0:
            raise EmployeeImportError(
                f"第{line_no}行：{field_name}不能为负数，导入已终止。"
            )
        return value

    # -------------------------------------------------------------- statistics
    def get_statistics(self) -> dict:
        """Return summary statistics of the loaded employee list."""
        total = len(self.employees)
        dept_counts = {}
        for employee in self.employees:
            dept = department_of(employee["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1

        departments = {}
        for dept in sorted(dept_counts):
            count = dept_counts[dept]
            departments[dept] = (count, count / total if total else 0.0)

        scores = [employee["score"] for employee in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": sum(scores) / total if total else 0.0,
        }

    def print_statistics(self) -> None:
        """Print the summary statistics."""
        if not self.employees:
            print("No employee data loaded.")
            return
        stats = self.get_statistics()
        print("=== Employee Statistics ===")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept, (count, ratio) in stats["departments"].items():
            print(f"  Department {dept}: {count} ({ratio * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    # ----------------------------------------------------------- preview/query
    def preview(self, descending: bool = True) -> list:
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:10]

    def print_preview(self, descending: bool = True) -> None:
        """Print the top 10 records sorted by tenure."""
        if not self.employees:
            print("No employee data loaded.")
            return
        rows = self.preview(descending)
        order_text = "descending" if descending else "ascending"
        print(f"Top {len(rows)} records sorted by tenure ({order_text}):")
        print(f"{'No.':<5}{'Name':<12}{'Employee ID':<14}{'Points':<8}{'Tenure(m)':<10}")
        for index, row in enumerate(rows, start=1):
            print(
                f"{index:<5}{row['name']:<12}{row['employee_id']:<14}"
                f"{row['score']:<8}{row['tenure']:<10}"
            )

    def query_by_id(self, employee_id: str):
        """Return the employee with the exact ID, or None if not found."""
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
