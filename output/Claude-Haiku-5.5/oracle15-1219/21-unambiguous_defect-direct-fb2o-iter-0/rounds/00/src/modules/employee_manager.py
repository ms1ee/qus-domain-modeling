"""Employee list import, validation, statistics, preview and query."""

import csv
import os
from statistics import mean

from utils.file_utils import FileUtils
from utils.formatting import format_table

DEPARTMENT_PREFIX_LENGTH = 2
PREVIEW_SIZE = 10
HEADER_KEYWORDS = (
    "name", "id", "score", "point", "tenure", "month",
    "姓名", "工号", "积分", "工龄", "司龄",
)
PREVIEW_HEADERS = ["No.", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]


class ImportValidationError(Exception):
    """Raised when an employee list cannot be imported."""


def get_department(employee_id):
    """Department code is taken from the first two digits of the employee ID."""
    return str(employee_id)[:DEPARTMENT_PREFIX_LENGTH]


def _is_int_text(text):
    try:
        int(text)
        return True
    except (TypeError, ValueError):
        return False


class EmployeeManager:
    """Handles importing and managing the employee list."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path):
        """Read and validate an employee CSV/TXT file. Raises ImportValidationError."""
        if not path:
            raise ImportValidationError("未指定文件路径。")
        if not os.path.isfile(path):
            raise ImportValidationError(f"文件不存在：{path}")
        try:
            text = self.file_utils.read_text(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise ImportValidationError(f"无法读取文件：{exc}")
        return self.parse_lines(text.splitlines())

    def parse_lines(self, lines):
        """Parse lines of text into employee dictionaries. Raises ImportValidationError."""
        employees = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line)
            while fields and fields[-1] == "":
                fields.pop()

            if first_data_line:
                first_data_line = False
                if self._is_header(fields):
                    continue

            if len(fields) < 4 or any(not f for f in fields[:4]):
                raise ImportValidationError(
                    f"第 {line_no} 行：字段缺失，应包含姓名、工号、参与积分、工龄（月）四个字段。"
                )
            if len(fields) > 4:
                raise ImportValidationError(
                    f"第 {line_no} 行：字段数量错误，应仅包含姓名、工号、参与积分、工龄（月）四个字段。"
                )

            name, employee_id, score_text, tenure_text = fields
            if not (employee_id[:DEPARTMENT_PREFIX_LENGTH].isdigit()
                    and len(employee_id) >= DEPARTMENT_PREFIX_LENGTH):
                raise ImportValidationError(
                    f"第 {line_no} 行：工号格式错误，工号前两位必须为数字（用于部门识别）。"
                )
            score = self._parse_non_negative_int(score_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄（月）")

            if employee_id in seen_ids:
                raise ImportValidationError(f"第 {line_no} 行：工号 '{employee_id}' 重复。")
            seen_ids.add(employee_id)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
                "department": get_department(employee_id),
            })

        if not employees:
            raise ImportValidationError("名单为空，未导入任何记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            delimiter = ","
        elif "\t" in line:
            delimiter = "\t"
        elif ";" in line:
            delimiter = ";"
        else:
            return line.split()
        row = next(csv.reader([line], delimiter=delimiter), [])
        return [field.strip() for field in row]

    @staticmethod
    def _is_header(fields):
        if len(fields) < 3:
            return False
        joined = " ".join(fields).lower()
        has_keyword = any(keyword in joined for keyword in HEADER_KEYWORDS)
        return has_keyword and not _is_int_text(fields[2])

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_name):
        try:
            value = int(text)
        except ValueError:
            raise ImportValidationError(
                f"第 {line_no} 行：{field_name}必须为整数，当前值为 '{text}'。"
            )
        if value < 0:
            raise ImportValidationError(
                f"第 {line_no} 行：{field_name}不能为负数，当前值为 '{text}'。"
            )
        return value

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def summarize(self, employees):
        """Return summary statistics for the employee list."""
        total = len(employees)
        counts = {}
        for employee in employees:
            dept = get_department(employee["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        dept_rows = [(dept, count, count / total * 100) for dept, count in sorted(counts.items())]
        scores = [employee["score"] for employee in employees]
        return {
            "total": total,
            "departments": dept_rows,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": round(mean(scores), 2),
        }

    def print_summary(self, employees):
        if not employees:
            print("No employee records to summarize.")
            return
        summary = self.summarize(employees)
        print("\n--- Employee List Summary ---")
        print(f"Total number of people: {summary['total']}")
        print("\nDepartment headcount ratios (department = first 2 digits of employee ID):")
        rows = [(dept, count, f"{ratio:.2f}%") for dept, count, ratio in summary["departments"]]
        print(format_table(["Department", "Headcount", "Ratio"], rows))
        print("\nParticipation points distribution:")
        print(f"  Maximum: {summary['score_max']}")
        print(f"  Minimum: {summary['score_min']}")
        print(f"  Average: {summary['score_avg']}")

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview(self, employees, descending=True):
        """Show the top 10 records sorted by length of employment."""
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=descending)[:PREVIEW_SIZE]
        order_text = "descending" if descending else "ascending"
        print(f"\n--- Preview: top {len(ordered)} records by length of employment ({order_text}) ---")
        rows = [
            (index, e["name"], e["employee_id"], get_department(e["employee_id"]), e["score"], e["tenure"])
            for index, e in enumerate(ordered, start=1)
        ]
        print(format_table(PREVIEW_HEADERS, rows))
        return ordered

    def query_by_id(self, employees, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for employee in employees:
            if str(employee["employee_id"]) == target:
                return employee
        return None

    def print_employee_detail(self, employee):
        print("\n--- Employee Detail ---")
        print(f"Name:              {employee['name']}")
        print(f"Employee ID:       {employee['employee_id']}")
        print(f"Department:        {get_department(employee['employee_id'])}")
        print(f"Participation pts: {employee['score']}")
        print(f"Tenure (months):   {employee['tenure']}")
