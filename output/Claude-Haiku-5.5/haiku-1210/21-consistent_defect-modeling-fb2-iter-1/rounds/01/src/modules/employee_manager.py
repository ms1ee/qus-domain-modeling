"""Employee list import, statistics, preview and query."""

from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils

PREVIEW_SIZE = 10
HEADER_KEYWORDS = ("name", "姓名")


class EmployeeFormatError(Exception):
    """Raised when an employee list cannot be imported. The message is in Chinese."""


class EmployeeManager:
    """Manages the imported employee list."""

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

    @property
    def total_count(self):
        return len(self._employees)

    def import_file(self, path):
        """Import a CSV/text file with name, employee ID, points and tenure per line.

        Raises EmployeeFormatError (Chinese message) and leaves the current list
        unchanged if the file is missing or malformed.
        """
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeFormatError(f"文件不存在：{path}，导入已终止。")
        except OSError as exc:
            raise EmployeeFormatError(f"无法读取文件：{exc}，导入已终止。")

        employees = self.parse_lines(lines)
        self._employees = employees
        self._source_file_path = path
        self._imported_at = datetime.now()
        return self.employees

    def parse_lines(self, lines):
        """Parse text lines into employee dicts."""
        records = []
        first_record_line = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split(line)
            if first_record_line:
                first_record_line = False
                if fields and fields[0].strip().lower() in HEADER_KEYWORDS:
                    continue  # optional header row
            records.append(self._parse_record(fields, line_no))
        if not records:
            raise EmployeeFormatError("文件中没有有效的员工记录，导入已终止。")
        return records

    @staticmethod
    def _split(line):
        line = line.replace("，", ",")
        if "," in line:
            return line.split(",")
        if "\t" in line:
            return line.split("\t")
        return line.split()

    @staticmethod
    def _parse_record(fields, line_no):
        parts = [field.strip() for field in fields]
        if len(parts) < 4 or any(not part for part in parts[:4]):
            raise EmployeeFormatError(
                f"第{line_no}行缺少必要字段（姓名、工号、参与积分、工龄），导入已终止。"
            )
        if len(parts) > 4:
            raise EmployeeFormatError(
                f"第{line_no}行字段数量不正确（应为姓名、工号、参与积分、工龄共4项），导入已终止。"
            )
        name, employee_id, points_text, tenure_text = parts
        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeFormatError(
                f"第{line_no}行工号格式不正确（工号前两位应为数字），导入已终止。"
            )
        try:
            points = int(points_text)
        except ValueError:
            raise EmployeeFormatError(f"第{line_no}行参与积分必须为整数，导入已终止。")
        try:
            tenure = int(tenure_text)
        except ValueError:
            raise EmployeeFormatError(f"第{line_no}行工龄（月）必须为整数，导入已终止。")
        if tenure < 0:
            raise EmployeeFormatError(f"第{line_no}行工龄（月）不能为负数，导入已终止。")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    def print_statistics(self):
        """Print total count, department headcount ratios and points distribution."""
        if not self._employees:
            print("No employee list has been imported.")
            return
        total = len(self._employees)
        scores = [e["score"] for e in self._employees]
        departments = Counter(e["employee_id"][:2] for e in self._employees)

        print("=== Employee List Statistics ===")
        print(f"Source file: {self._source_file_path}")
        print(f"Imported at: {self._imported_at:%Y-%m-%d %H:%M:%S}")
        print(f"Total employees: {total}")
        print("")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        print(f"  {'Dept':<6}{'Headcount':>10}{'Ratio':>10}")
        for code in sorted(departments):
            count = departments[code]
            print(f"  {code:<6}{count:>10}{count / total * 100:>9.2f}%")
        print("")
        print("Participation points distribution:")
        print(f"  Maximum: {max(scores)}")
        print(f"  Minimum: {min(scores)}")
        print(f"  Average: {sum(scores) / total:.2f}")

    def preview(self, order="desc"):
        """Print the top 10 records sorted by length of employment."""
        if not self._employees:
            print("No employee list has been imported.")
            return
        reverse = order != "asc"
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=reverse)
        label = "descending" if reverse else "ascending"
        print(f"=== Preview: top {PREVIEW_SIZE} by length of employment ({label}) ===")
        self._print_table(ordered[:PREVIEW_SIZE])

    def query(self, employee_id):
        """Return the employee dict with the exact employee ID, or None."""
        target = employee_id.strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return employee
        return None

    @staticmethod
    def _print_table(rows):
        print(f"  {'No.':<5}{'Name':<12}{'Employee ID':<14}{'Department':<12}{'Points':>8}{'Tenure(m)':>11}")
        for index, employee in enumerate(rows, start=1):
            print(
                f"  {index:<5}{employee['name']:<12}{employee['employee_id']:<14}"
                f"{employee['employee_id'][:2]:<12}{employee['score']:>8}{employee['tenure']:>11}"
            )
