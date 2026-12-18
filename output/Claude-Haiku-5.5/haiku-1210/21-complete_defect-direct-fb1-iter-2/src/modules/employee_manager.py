"""Employee list import, summary statistics, preview and query."""

import csv
import re
from collections import Counter

from utils.file_utils import FileUtils
from utils.stats import mean


HEADER_KEYWORDS = {"name", "姓名"}
EMPLOYEE_ID_PATTERN = re.compile(r"^[0-9A-Za-z]{2,}$")


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported."""


class EmployeeManager:
    """Manages the employee list loaded from CSV/text files."""

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import an employee file. Returns a copy of the loaded employee list."""
        path = path.strip().strip('"').strip("'")
        try:
            lines = self._file_utils.read_text_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}")
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}")
        employees = self.parse_lines(lines)
        self.employees = employees
        return list(employees)

    def parse_lines(self, lines):
        """Parse raw text lines into employee dictionaries."""
        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)
            if first_record:
                first_record = False
                if fields and fields[0].lower() in HEADER_KEYWORDS:
                    continue  # optional header line
            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：应包含姓名、员工编号、参与积分、工龄四个字段，"
                    f"实际为{len(fields)}个字段。"
                )
            name, emp_id, points_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{line_no}行格式错误：缺少姓名字段。")
            if not emp_id:
                raise EmployeeImportError(f"第{line_no}行格式错误：缺少员工编号字段。")
            if not EMPLOYEE_ID_PATTERN.match(emp_id):
                raise EmployeeImportError(
                    f"第{line_no}行员工编号格式错误：'{emp_id}' 应为至少2位的字母或数字。"
                )
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行员工编号重复：'{emp_id}'。")
            if not points_text:
                raise EmployeeImportError(f"第{line_no}行格式错误：缺少参与积分字段。")
            score = self._parse_int(points_text, line_no, "参与积分")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行格式错误：缺少工龄字段。")
            tenure = self._parse_int(tenure_text, line_no, "工龄")
            if score < 0 or tenure < 0:
                raise EmployeeImportError(f"第{line_no}行数值错误：参与积分和工龄不能为负数。")
            seen_ids.add(emp_id)
            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
                "department": emp_id[:2],
            })
        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            row = next(csv.reader([line]))
        elif "\t" in line:
            row = line.split("\t")
        else:
            row = line.split()
        return [field.strip() for field in row]

    @staticmethod
    def _parse_int(text, line_no, field_name):
        try:
            return int(text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行格式错误：{field_name}必须为整数。")

    # ------------------------------------------------------------------ statistics
    def department_stats(self, employees=None):
        """Return a list of (department, headcount, percentage) tuples."""
        employees = self.employees if employees is None else employees
        total = len(employees)
        if total == 0:
            return []
        counts = Counter(e["employee_id"][:2] for e in employees)
        return [(dept, counts[dept], counts[dept] / total * 100.0) for dept in sorted(counts)]

    def score_stats(self, employees=None):
        """Return (max, min, average) of participation points."""
        employees = self.employees if employees is None else employees
        scores = [e["score"] for e in employees]
        if not scores:
            return None
        return max(scores), min(scores), mean(scores)

    def print_summary(self):
        """Print total headcount, department ratios and points distribution."""
        employees = self.employees
        if not employees:
            print("No employee data loaded.")
            return
        print("\n========== Employee Summary ==========")
        print(f"Total number of people: {len(employees)}")
        print("Department headcount ratios (first 2 digits of employee ID):")
        for dept, count, pct in self.department_stats():
            print(f"  Dept {dept}: {count} ({pct:.2f}%)")
        max_s, min_s, avg_s = self.score_stats()
        print("Participation points distribution:")
        print(f"  Maximum: {max_s}")
        print(f"  Minimum: {min_s}")
        print(f"  Average: {avg_s:.2f}")
        print("======================================")

    # ------------------------------------------------------------------ preview / query
    def preview(self, descending=True):
        """Return the top records sorted by length of employment."""
        ranked = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ranked[:self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Return the employee with the exact ID, or None."""
        target = (employee_id or "").strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None

    @staticmethod
    def format_records(records):
        """Format employee records as printable table lines."""
        header = (f"{'No.':<5}{'Name':<12}{'Employee ID':<14}{'Dept':<6}"
                  f"{'Points':>8}{'Tenure(m)':>11}")
        lines = [header, "-" * len(header)]
        for index, record in enumerate(records, start=1):
            lines.append(
                f"{index:<5}{record['name']:<12}{record['employee_id']:<14}"
                f"{record['employee_id'][:2]:<6}{record['score']:>8}{record['tenure']:>11}"
            )
        return lines
