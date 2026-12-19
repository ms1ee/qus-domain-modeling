"""Employee list management: import, validation, statistics, preview and query."""

import csv
import datetime
import re

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee file cannot be imported (message is in Chinese)."""


class EmployeeManager:
    """Manages the imported employee list.

    Each employee is a dict with keys: "name", "employee_id", "score"
    (participation points) and "tenure" (length of employment in months).
    """

    HEADER_WORDS = {"name", "姓名"}
    PREVIEW_SIZE = 10

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()
        self.source_file = None
        self.imported_at = None

    @property
    def employees(self):
        return self._employees

    @property
    def total_count(self):
        return len(self._employees)

    def is_loaded(self):
        return bool(self._employees)

    def import_file(self, path):
        """Import an employee CSV/text file. Returns the number of imported employees.

        On any error an EmployeeImportError with a Chinese message is raised and
        the currently loaded list is left unchanged.
        """
        try:
            text = self._file_utils.read_text(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}")
        except ValueError:
            raise EmployeeImportError("文件编码无法识别，请使用 UTF-8 或 GBK 编码保存。")
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}")

        employees = self.parse_text(text)
        self._employees = employees
        self.source_file = path
        self.imported_at = datetime.datetime.now()
        return len(employees)

    def parse_text(self, text):
        """Parse CSV/tab-separated text into a list of employee dicts."""
        numbered = [(no, line) for no, line in enumerate(text.splitlines(), start=1)
                    if line.strip()]
        if not numbered:
            raise EmployeeImportError("文件为空，没有可导入的员工记录。")

        delimiter = "\t" if "\t" in numbered[0][1] else ","
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, line in numbered:
            try:
                row = next(csv.reader([line], delimiter=delimiter, skipinitialspace=True))
            except csv.Error:
                raise EmployeeImportError(f"第{line_no}行格式错误：无法解析该行内容。")
            fields = [field.strip() for field in row]
            while fields and fields[-1] == "":
                fields.pop()

            if first_record:
                first_record = False
                if fields and fields[0].lower() in self.HEADER_WORDS:
                    continue

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：缺少必填字段"
                    "（需要 姓名、工号、参与积分、在职月数 四个字段）。")
            if len(fields) > 4:
                raise EmployeeImportError(f"第{line_no}行格式错误：字段数量超过 4 个。")

            name, employee_id, points_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{line_no}行错误：姓名不能为空。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行错误：工号不能为空。")
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{line_no}行错误：工号格式不正确，工号前两位应为部门代码数字。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行错误：工号 {employee_id} 重复。")
            seen_ids.add(employee_id)

            score = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "在职月数")

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _parse_non_negative_int(text, line_no, label):
        if not re.fullmatch(r"[+-]?\d+", text):
            raise EmployeeImportError(f"第{line_no}行错误：{label}必须为整数。")
        value = int(text)
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行错误：{label}不能为负数。")
        return value

    @staticmethod
    def department_of(employee_id):
        """Department code: the first 2 characters of the employee ID."""
        return employee_id[:2]

    def department_ratios(self):
        """Return a sorted list of (department code, headcount, ratio)."""
        counts = {}
        for emp in self._employees:
            code = self.department_of(emp["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        total = len(self._employees)
        return [(code, counts[code], counts[code] / total) for code in sorted(counts)]

    def points_statistics(self):
        """Return (maximum, minimum, average) of participation points."""
        if not self._employees:
            return 0, 0, 0.0
        scores = [emp["score"] for emp in self._employees]
        return max(scores), min(scores), sum(scores) / len(scores)

    def summary_text(self):
        """Human-readable summary statistics of the loaded list."""
        if not self._employees:
            return "No employee list loaded."
        lines = [
            "=== Employee List Summary ===",
            f"Source file: {self.source_file}",
            f"Imported at: {self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"Total employees: {self.total_count}",
            "Department headcount ratios:",
        ]
        for code, headcount, ratio in self.department_ratios():
            lines.append(f"  Department {code}: {headcount} ({ratio:.2%})")
        maximum, minimum, average = self.points_statistics()
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {maximum}")
        lines.append(f"  Minimum: {minimum}")
        lines.append(f"  Average: {average:.2f}")
        return "\n".join(lines)

    def preview(self, order="desc"):
        """Return up to 10 employees sorted by length of employment.

        order: "asc" for ascending or "desc" for descending.
        """
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(self._employees, key=lambda emp: emp["tenure"],
                         reverse=(order == "desc"))
        return [dict(emp) for emp in ordered[:self.PREVIEW_SIZE]]

    def preview_text(self, order="desc"):
        """Formatted preview table of the top 10 records."""
        if not self._employees:
            return "No employee list loaded."
        label = "descending" if order == "desc" else "ascending"
        lines = [f"=== Top {self.PREVIEW_SIZE} by length of employment ({label}) ==="]
        for index, emp in enumerate(self.preview(order), start=1):
            lines.append(f"{index}. {self.format_employee(emp)}")
        return "\n".join(lines)

    def query(self, employee_id):
        """Find an employee by exact employee ID. Returns a dict copy or None."""
        target = (employee_id or "").strip()
        for emp in self._employees:
            if emp["employee_id"] == target:
                return dict(emp)
        return None

    @staticmethod
    def format_employee(emp):
        return (f"Name: {emp['name']} | ID: {emp['employee_id']} | "
                f"Dept: {EmployeeManager.department_of(emp['employee_id'])} | "
                f"Points: {emp['score']} | Tenure: {emp['tenure']} months")
