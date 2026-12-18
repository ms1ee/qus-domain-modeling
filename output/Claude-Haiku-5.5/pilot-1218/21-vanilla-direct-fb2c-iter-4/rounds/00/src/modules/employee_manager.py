"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils


SPLIT_PATTERN = re.compile(r"\s*[,;，\t]\s*")
HEADER_KEYWORDS = ("name", "employee", "id", "score", "points", "tenure",
                   "months", "姓名", "工号", "编号", "积分", "工龄")
PREVIEW_LIMIT = 10


class ImportValidationError(Exception):
    """Raised when the employee file is invalid; the import is terminated."""


def department_of(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


def _parse_non_negative_int(text):
    if re.fullmatch(r"\d+", text or ""):
        return int(text)
    return None


class EmployeeManager:
    """Manages the employee list loaded from a CSV/text file."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._employees = []
        self._source_path = None

    @property
    def employees(self):
        """Return a shallow copy of the employee list (each employee is a dict)."""
        return list(self._employees)

    @property
    def source_path(self):
        return self._source_path

    def has_data(self):
        return bool(self._employees)

    def import_file(self, path):
        """Import employees from file. Returns the number of imported employees."""
        lines = self._file_utils.read_text_lines(path)
        employees = self.parse_lines(lines)
        self._employees = employees
        self._source_path = path
        return len(employees)

    def parse_lines(self, lines):
        """Parse lines of 'name, employee_id, points, tenure' records with validation."""
        employees = []
        seen_ids = set()
        first_data_line = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff")
            if not line or line.startswith("#"):
                continue
            fields = [field.strip() for field in SPLIT_PATTERN.split(line)]
            if first_data_line:
                first_data_line = False
                if self._is_header(fields):
                    continue

            if len(fields) < 4 or any(field == "" for field in fields[:4]):
                raise ImportValidationError(
                    f"第{line_no}行数据不完整：缺少必填字段（姓名、员工编号、参与积分、工龄）。导入已终止。")
            if len(fields) > 4:
                raise ImportValidationError(
                    f"第{line_no}行格式错误：应为“姓名,员工编号,参与积分,工龄”。导入已终止。")

            name, employee_id, score_text, tenure_text = fields
            if len(employee_id) < 2:
                raise ImportValidationError(
                    f"第{line_no}行员工编号格式错误：至少需要2位字符。导入已终止。")

            score = _parse_non_negative_int(score_text)
            if score is None:
                raise ImportValidationError(
                    f"第{line_no}行参与积分格式错误：必须为非负整数。导入已终止。")

            tenure = _parse_non_negative_int(tenure_text)
            if tenure is None:
                raise ImportValidationError(
                    f"第{line_no}行工龄格式错误：必须为非负整数（单位：月）。导入已终止。")

            if employee_id in seen_ids:
                raise ImportValidationError(
                    f"第{line_no}行员工编号重复：{employee_id}。导入已终止。")
            seen_ids.add(employee_id)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise ImportValidationError("文件中未找到有效的员工记录。导入已终止。")
        return employees

    def _is_header(self, fields):
        joined = " ".join(fields).lower()
        has_keyword = any(keyword in joined for keyword in HEADER_KEYWORDS)
        if not has_keyword:
            return False
        if len(fields) < 3:
            return True
        return _parse_non_negative_int(fields[2]) is None or len(fields) < 4 \
            or _parse_non_negative_int(fields[3]) is None

    def get_statistics(self):
        """Return summary statistics for the imported employees."""
        total = len(self._employees)
        if total == 0:
            return None
        dept_counts = Counter(department_of(e["employee_id"]) for e in self._employees)
        dept_ratios = {dept: count / total for dept, count in sorted(dept_counts.items())}
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "department_counts": dict(sorted(dept_counts.items())),
            "department_ratios": dept_ratios,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_statistics(self):
        """Print summary statistics of the imported list."""
        stats = self.get_statistics()
        if stats is None:
            print("尚未导入员工名单。No employee data loaded.")
            return
        print("=" * 50)
        print("Employee List Statistics")
        print("=" * 50)
        print(f"Total employees: {stats['total']}")
        print("Department-wise headcount ratio:")
        for dept, count in stats["department_counts"].items():
            ratio = stats["department_ratios"][dept] * 100
            print(f"  Department {dept}: {count} ({ratio:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")
        print("=" * 50)

    def preview(self, descending=False, limit=PREVIEW_LIMIT):
        """Return up to `limit` records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return employee
        return None
