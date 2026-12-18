"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils
from utils.table_utils import format_table


class ImportFormatError(Exception):
    """Raised when the employee list file is missing fields or malformed."""


FIELD_SEPARATOR = re.compile(r"[,\t]")
HEADER_KEYWORDS = ("name", "employee", "points", "tenure", "姓名", "工号", "积分", "工龄")
EMPLOYEE_ID_PATTERN = re.compile(r"\d{2}[A-Za-z0-9]*")
INTEGER_PATTERN = re.compile(r"\d+")
PREVIEW_SIZE = 10
EMPLOYEE_TABLE_HEADERS = ["No.", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]


def get_department(employee_id):
    """Department code: the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Manages the loaded employee list."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []
        self._source_path = None

    @property
    def employees(self):
        """Return a shallow copy of the loaded employee list."""
        return list(self._employees)

    @property
    def source_path(self):
        return self._source_path

    def has_employees(self):
        return bool(self._employees)

    def import_file(self, path):
        """Import employees from a CSV/text file. Returns the number imported.

        On any error an ImportFormatError with a Chinese message is raised and
        the current list is left unchanged.
        """
        path = path.strip().strip('"').strip("'")
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise ImportFormatError("文件不存在：{}".format(path))
        except OSError as exc:
            raise ImportFormatError("无法读取文件：{}".format(exc))
        except ValueError as exc:
            raise ImportFormatError(str(exc))
        employees = self.parse_lines(lines)
        self._employees = employees
        self._source_path = path
        return len(employees)

    def parse_lines(self, lines):
        """Parse text lines into employee dictionaries."""
        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = [field.strip() for field in FIELD_SEPARATOR.split(line)]
            if first_record and self._is_header(fields):
                first_record = False
                continue
            first_record = False

            if len(fields) != 4:
                raise ImportFormatError(
                    "第{}行格式错误：每行必须包含姓名、工号、参与积分、工龄4个字段，"
                    "当前为{}个字段。导入已终止。".format(line_no, len(fields)))
            name, employee_id, points_text, tenure_text = fields

            labels = (("姓名", name), ("工号", employee_id),
                      ("参与积分", points_text), ("工龄", tenure_text))
            missing = [label for label, value in labels if not value]
            if missing:
                raise ImportFormatError(
                    "第{}行缺少必要字段：{}。导入已终止。".format(line_no, "、".join(missing)))

            if not EMPLOYEE_ID_PATTERN.fullmatch(employee_id):
                raise ImportFormatError(
                    "第{}行格式错误：工号必须以两位数字开头（用于识别部门）。导入已终止。".format(line_no))
            if employee_id in seen_ids:
                raise ImportFormatError(
                    "第{}行格式错误：工号 {} 重复。导入已终止。".format(line_no, employee_id))
            if not INTEGER_PATTERN.fullmatch(points_text):
                raise ImportFormatError(
                    "第{}行格式错误：参与积分必须为非负整数。导入已终止。".format(line_no))
            if not INTEGER_PATTERN.fullmatch(tenure_text):
                raise ImportFormatError(
                    "第{}行格式错误：工龄必须为非负整数（月）。导入已终止。".format(line_no))

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": int(points_text),
                "tenure": int(tenure_text),
            })

        if not employees:
            raise ImportFormatError("文件中没有有效的员工记录。导入已终止。")
        return employees

    @staticmethod
    def _is_header(fields):
        joined = " ".join(fields).lower()
        if not any(keyword in joined for keyword in HEADER_KEYWORDS):
            return False
        return len(fields) < 3 or not INTEGER_PATTERN.fullmatch(fields[2])

    def _require_loaded(self):
        if not self._employees:
            raise ValueError("No employee list loaded.")

    def get_statistics(self):
        """Return summary statistics of the loaded list."""
        self._require_loaded()
        total = len(self._employees)
        counts = Counter(get_department(e["employee_id"]) for e in self._employees)
        department_counts = dict(sorted(counts.items()))
        department_ratios = {dept: count / total for dept, count in department_counts.items()}
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "department_counts": department_counts,
            "department_ratios": department_ratios,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_statistics(self):
        stats = self.get_statistics()
        print("\n=== Employee List Statistics ===")
        print("Total employees: {}".format(stats["total"]))
        print("Department headcount ratios:")
        for dept, count in stats["department_counts"].items():
            ratio = stats["department_ratios"][dept]
            print("  Department {}: {} ({:.2%})".format(dept, count, ratio))
        print("Participation points: max {}, min {}, average {:.2f}".format(
            stats["score_max"], stats["score_min"], stats["score_avg"]))

    def preview(self, ascending=False):
        """Return the top 10 records sorted by length of employment."""
        self._require_loaded()
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[:PREVIEW_SIZE]

    def query(self, employee_id):
        """Return the employee with exactly this ID, or None."""
        self._require_loaded()
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return employee
        return None

    @staticmethod
    def format_employees(employees):
        """Return table lines for a list of employees."""
        rows = [[index, e["name"], e["employee_id"], get_department(e["employee_id"]),
                 e["score"], e["tenure"]]
                for index, e in enumerate(employees, start=1)]
        return format_table(EMPLOYEE_TABLE_HEADERS, rows)
