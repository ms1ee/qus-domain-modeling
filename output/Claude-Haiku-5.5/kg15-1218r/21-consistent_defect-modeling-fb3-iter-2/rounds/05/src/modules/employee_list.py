"""Employee list import, statistics, preview and query."""

import re
from datetime import datetime

from utils.file_utils import FileUtils


DELIMITER_PATTERN = re.compile(r"[,\t;\uff0c\uff1b]")
HEADER_KEYWORDS = ("name", "employee", "\u59d3\u540d", "\u5de5\u53f7")
PREVIEW_SIZE = 10


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


def department_code(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return employee_id[:2]


def format_employee_table(records):
    """Return a formatted text table for a list of employee dicts."""
    header = (
        f"{'No.':<5}{'Name':<16}{'Employee ID':<16}"
        f"{'Dept':<8}{'Points':<10}{'Tenure(months)':<14}"
    )
    lines = [header, "-" * len(header)]
    if not records:
        lines.append("(no records)")
    for index, record in enumerate(records, start=1):
        lines.append(
            f"{index:<5}{record['name']:<16}{record['employee_id']:<16}"
            f"{department_code(record['employee_id']):<8}"
            f"{record['score']:<10}{record['tenure']:<14}"
        )
    return "\n".join(lines)


class EmployeeList:
    """Holds the imported employee list and related statistics."""

    def __init__(self):
        self.source_file_path = ""
        self.imported_at = None
        self.employees = []
        self._file_utils = FileUtils()

    @property
    def total_count(self):
        return len(self.employees)

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path):
        """Import employees from a CSV/text file. Terminates on any error."""
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}")
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"无法读取文件（{exc}）")

        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file_path = path
        self.imported_at = datetime.now()
        return self.total_count

    def parse_lines(self, lines):
        """Parse raw lines into employee dicts; raises EmployeeImportError on error."""
        employees = []
        seen_ids = set()
        first_content_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue

            if first_content_line:
                first_content_line = False
                if self._is_header(line):
                    continue

            parts = [part.strip() for part in DELIMITER_PATTERN.split(line)]
            if len(parts) == 1:
                parts = line.split()
            while parts and parts[-1] == "":
                parts.pop()

            if len(parts) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段缺失（需要4个字段：姓名、工号、参与积分、工作年限）。导入终止。"
                )
            if len(parts) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段数量过多（需要4个字段）。导入终止。"
                )

            name, employee_id, points_text, tenure_text = parts
            if not name or not employee_id or not points_text or not tenure_text:
                raise EmployeeImportError(
                    f"第{line_no}行存在缺失字段（姓名、工号、参与积分、工作年限均必须填写）。导入终止。"
                )
            if not re.fullmatch(r"\d{2}\S*", employee_id):
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号前两位必须为数字。导入终止。"
                )
            if not re.fullmatch(r"\d+", points_text):
                raise EmployeeImportError(
                    f"第{line_no}行参与积分格式错误：必须为非负整数。导入终止。"
                )
            if not re.fullmatch(r"\d+", tenure_text):
                raise EmployeeImportError(
                    f"第{line_no}行工作年限格式错误：必须为非负整数（月）。导入终止。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行工号重复：{employee_id}。导入终止。"
                )

            seen_ids.add(employee_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": int(points_text),
                    "tenure": int(tenure_text),
                }
            )

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。导入终止。")
        return employees

    @staticmethod
    def _is_header(line):
        lower = line.lower()
        has_digit = any(ch.isdigit() for ch in line)
        has_keyword = any(keyword in lower for keyword in HEADER_KEYWORDS)
        return has_keyword and not has_digit

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def department_statistics(self):
        """Return department headcount and headcount ratio, sorted by code."""
        counts = {}
        for employee in self.employees:
            code = department_code(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        total = self.total_count
        return [
            {
                "code": code,
                "headcount": counts[code],
                "headcount_ratio": counts[code] / total if total else 0.0,
            }
            for code in sorted(counts)
        ]

    def points_statistics(self):
        """Return max, min and average participation points."""
        if not self.employees:
            return {"max": 0, "min": 0, "average": 0.0}
        points = [employee["score"] for employee in self.employees]
        return {
            "max": max(points),
            "min": min(points),
            "average": sum(points) / len(points),
        }

    def show_summary(self):
        """Print summary statistics of the employee list."""
        print("\n--- Employee List Summary ---")
        print(f"Source file: {self.source_file_path}")
        print(f"Imported at: {self.imported_at:%Y-%m-%d %H:%M:%S}" if self.imported_at else "Imported at: -")
        print(f"Total number of people: {self.total_count}")

        print("\nDepartment headcount ratios:")
        print(f"  {'Dept':<8}{'Headcount':<12}{'Ratio':<10}")
        for item in self.department_statistics():
            print(f"  {item['code']:<8}{item['headcount']:<12}{item['headcount_ratio'] * 100:.2f}%")

        stats = self.points_statistics()
        print("\nParticipation points distribution:")
        print(f"  Maximum: {stats['max']}")
        print(f"  Minimum: {stats['min']}")
        print(f"  Average: {stats['average']:.2f}")
        print()

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview(self, descending=False):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Return the employee with the exact ID, or None."""
        for employee in self.employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None
