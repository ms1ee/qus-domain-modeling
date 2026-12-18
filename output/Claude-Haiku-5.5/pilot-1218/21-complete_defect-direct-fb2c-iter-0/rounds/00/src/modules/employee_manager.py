"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee file has missing fields or an invalid format."""


HEADER_KEYWORDS = {
    "name", "姓名",
    "points", "score", "participation points", "积分",
    "tenure", "months", "length of employment", "工龄",
    "employee id", "employee_id", "工号", "员工编号",
}
SPLIT_PATTERN = re.compile(r"[,\t;，；]")
PREVIEW_SIZE = 10


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    @property
    def employees(self):
        """Return a copy of the loaded employee records."""
        return [dict(emp) for emp in self._employees]

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def load_file(self, path):
        """Load employees from a CSV/TXT file. Returns the number of records.

        On any error an EmployeeImportError with a Chinese message is raised
        and the previously loaded list is left unchanged.
        """
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}，导入已终止。")
        except ValueError:
            raise EmployeeImportError("文件编码无法识别，导入已终止。")
        self._employees = self.parse_lines(lines)
        return len(self._employees)

    def parse_lines(self, lines):
        """Parse raw text lines into employee records."""
        records = []
        seen_ids = set()
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line)
            if not records and self._is_header(fields):
                continue

            if len(fields) < 4 or any(field == "" for field in fields[:4]):
                raise EmployeeImportError(
                    f"第{line_no}行字段缺失：每行必须包含姓名、员工编号、积分、工龄四个字段。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(f"第{line_no}行格式错误：字段数量超过4个。")

            name, emp_id, score_text, tenure_text = fields
            if not re.match(r"^\d{2}", emp_id):
                raise EmployeeImportError(
                    f"第{line_no}行员工编号格式错误：编号前两位必须为数字部门代码。"
                )
            if not re.fullmatch(r"\d+", score_text):
                raise EmployeeImportError(f"第{line_no}行积分格式错误：积分必须为非负整数。")
            if not re.fullmatch(r"\d+", tenure_text):
                raise EmployeeImportError(f"第{line_no}行工龄格式错误：工龄必须为非负整数（月）。")
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行员工编号重复：{emp_id}。")

            seen_ids.add(emp_id)
            records.append({
                "name": name,
                "employee_id": emp_id,
                "score": int(score_text),
                "tenure": int(tenure_text),
            })

        if not records:
            raise EmployeeImportError("文件中没有有效的员工数据，导入已终止。")
        return records

    @staticmethod
    def _split_fields(line):
        if SPLIT_PATTERN.search(line):
            parts = [part.strip() for part in SPLIT_PATTERN.split(line)]
        else:
            parts = line.split()
        while parts and parts[-1] == "":
            parts.pop()
        return parts

    @staticmethod
    def _is_header(fields):
        if len(fields) < 3:
            return False
        if fields[2].isdigit():
            return False
        return any(field.lower() in HEADER_KEYWORDS for field in fields)

    # ------------------------------------------------------------------
    # Department helper
    # ------------------------------------------------------------------
    @staticmethod
    def get_department(employee_id):
        """Department code is the first 2 digits of the employee ID."""
        return employee_id[:2]

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def compute_statistics(self):
        """Return summary statistics as a dictionary."""
        total = len(self._employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": 0,
                "score_min": 0,
                "score_avg": 0.0,
            }
        dept_counter = Counter(self.get_department(emp["employee_id"]) for emp in self._employees)
        departments = {
            dept: (count, count / total * 100.0)
            for dept, count in sorted(dept_counter.items())
        }
        scores = [emp["score"] for emp in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def display_statistics(self):
        """Print the summary statistics of the employee list."""
        if not self._employees:
            print("No employee data loaded.")
            return
        stats = self.compute_statistics()
        print("\n=== Employee List Summary ===")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios:")
        for dept, (count, pct) in stats["departments"].items():
            print(f"  Department {dept}: {count} ({pct:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")
        print()

    # ------------------------------------------------------------------
    # Preview and query
    # ------------------------------------------------------------------
    def preview(self, order="asc"):
        """Return top 10 records sorted by tenure ('asc' or 'desc')."""
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(self._employees, key=lambda emp: emp["tenure"], reverse=(order == "desc"))
        return [dict(emp) for emp in ordered[:PREVIEW_SIZE]]

    def display_preview(self, order="asc"):
        """Print the top 10 records sorted by tenure."""
        if not self._employees:
            print("No employee data loaded.")
            return
        label = "ascending" if order == "asc" else "descending"
        rows = self.preview(order)
        print(f"\n=== Preview: top {len(rows)} by tenure ({label}) ===")
        self._print_table(rows)
        print()

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        for emp in self._employees:
            if emp["employee_id"] == employee_id:
                return dict(emp)
        return None

    def display_query(self, employee_id):
        """Print the employee matching the given ID."""
        if not self._employees:
            print("No employee data loaded.")
            return
        emp = self.query_by_id(employee_id.strip())
        if emp is None:
            print(f"No employee found with ID: {employee_id}")
            return
        self._print_table([emp])

    def _print_table(self, rows):
        header = f"{'No.':>4} | {'Name':<12} | {'Employee ID':<12} | {'Dept':<4} | {'Points':>6} | {'Tenure(m)':>9}"
        print(header)
        print("-" * len(header))
        for index, emp in enumerate(rows, start=1):
            print(
                f"{index:>4} | {emp['name']:<12} | {emp['employee_id']:<12} | "
                f"{self.get_department(emp['employee_id']):<4} | {emp['score']:>6} | {emp['tenure']:>9}"
            )
