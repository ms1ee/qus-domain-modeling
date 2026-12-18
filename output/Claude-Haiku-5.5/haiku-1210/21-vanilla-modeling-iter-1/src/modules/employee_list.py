"""Employee list import, statistics, preview and query."""

from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list file cannot be imported."""


class EmployeeList:
    """Holds the imported employee list and related summary functions.

    Each employee is a dict with keys:
        "name", "employee_id", "score" (participation points), "tenure" (months)
    """

    PREVIEW_SIZE = 10

    def __init__(self):
        self.source_file = None
        self.imported_at = None
        self.employees = []
        self._file_utils = FileUtils()

    @property
    def total_count(self):
        return len(self.employees)

    def is_loaded(self):
        return bool(self.employees)

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import an employee list from a CSV/text file.

        On failure an EmployeeImportError with a Chinese message is raised and
        the previously loaded list is left untouched.
        Returns the number of imported employees.
        """
        try:
            text = self._file_utils.read_text_file(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"错误：文件不存在：{path}")
        except ValueError as exc:
            raise EmployeeImportError(f"错误：无法读取文件，编码不受支持（{exc}）")

        employees = self.parse_text(text)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return len(employees)

    def parse_text(self, text):
        """Parse CSV/text content into a list of employee dicts."""
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue

            fields = self._split_fields(line)

            if first_record:
                first_record = False
                # Optional header row: the points column is not an integer.
                if len(fields) >= 3 and self._parse_int(fields[2]) is None:
                    continue

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"错误：第{line_no}行格式错误：缺少字段，"
                    "每行必须包含姓名、工号、参与积分、工龄四个字段。"
                )

            name, employee_id, points_text, tenure_text = (f.strip() for f in fields[:4])

            if not name:
                raise EmployeeImportError(f"错误：第{line_no}行缺少姓名字段。")
            if not employee_id:
                raise EmployeeImportError(f"错误：第{line_no}行缺少工号字段。")
            if not points_text:
                raise EmployeeImportError(f"错误：第{line_no}行缺少参与积分字段。")
            if not tenure_text:
                raise EmployeeImportError(f"错误：第{line_no}行缺少工龄字段。")

            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"错误：第{line_no}行工号格式错误：工号前两位必须为部门代码数字。"
                )

            points = self._parse_int(points_text)
            if points is None or points < 0:
                raise EmployeeImportError(
                    f"错误：第{line_no}行参与积分必须为非负整数。"
                )

            tenure = self._parse_int(tenure_text)
            if tenure is None or tenure < 0:
                raise EmployeeImportError(
                    f"错误：第{line_no}行工龄必须为非负整数（月）。"
                )

            if employee_id in seen_ids:
                raise EmployeeImportError(f"错误：第{line_no}行工号重复：{employee_id}")
            seen_ids.add(employee_id)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("错误：文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            return line.split(",")
        if "\t" in line:
            return line.split("\t")
        return line.split()

    @staticmethod
    def _parse_int(text):
        text = text.strip()
        try:
            return int(text)
        except ValueError:
            return None

    # ------------------------------------------------------------- statistics
    def get_summary(self):
        """Return summary statistics for the loaded list."""
        total = len(self.employees)
        if total == 0:
            return {
                "total_people": 0,
                "departments": [],
                "max_points": None,
                "min_points": None,
                "average_points": None,
            }

        counts = Counter(self.department_of(e["employee_id"]) for e in self.employees)
        departments = [
            {"code": code, "headcount": counts[code], "ratio": counts[code] / total * 100.0}
            for code in sorted(counts)
        ]
        points = [e["score"] for e in self.employees]
        return {
            "total_people": total,
            "departments": departments,
            "max_points": max(points),
            "min_points": min(points),
            "average_points": sum(points) / total,
        }

    def format_summary(self):
        """Return the summary as printable lines."""
        summary = self.get_summary()
        lines = [
            f"员工总人数：{summary['total_people']}",
            "部门人数占比：",
        ]
        for dept in summary["departments"]:
            lines.append(
                f"  部门 {dept['code']}：{dept['headcount']} 人（{dept['ratio']:.2f}%）"
            )
        if summary["total_people"]:
            lines.append(f"参与积分最大值：{summary['max_points']}")
            lines.append(f"参与积分最小值：{summary['min_points']}")
            lines.append(f"参与积分平均值：{summary['average_points']:.2f}")
        return lines

    # ---------------------------------------------------------- preview/query
    def preview(self, ascending=True):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[: self.PREVIEW_SIZE]

    def query_by_id(self, employee_id):
        """Return the employee with the given ID, or None if not found."""
        for employee in self.employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None

    @staticmethod
    def department_of(employee_id):
        """Department code is the first 2 digits of the employee ID."""
        return str(employee_id)[:2]
