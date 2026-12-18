"""Employee list import, validation, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


HEADER_NAMES = ("name", "姓名")
INTEGER_PATTERN = re.compile(r"\d+")
EMPLOYEE_ID_PATTERN = re.compile(r"\d{2,}")
FIELD_COUNT = 4


def department_of(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeManager:
    """Manages the in-memory employee list."""

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    @property
    def employees(self):
        """Return a shallow copy of the employee list."""
        return [dict(e) for e in self._employees]

    def has_employees(self):
        return bool(self._employees)

    def import_from_file(self, path):
        """Import the employee list from a CSV/text file.

        Returns the number of imported employees. Raises EmployeeImportError
        with a Chinese message on any failure; the previous list is kept.
        """
        try:
            content = self._file_utils.read_text_file(path)
        except FileNotFoundError:
            raise EmployeeImportError("导入失败：文件不存在，请检查路径。")
        except ValueError as exc:
            raise EmployeeImportError(f"导入失败：{exc}")
        except OSError as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件（{exc}）。")

        employees = self.parse_content(content)
        self._employees = employees
        return len(employees)

    def parse_content(self, content):
        """Parse text content into a list of employee dictionaries."""
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw_line in enumerate(content.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line)

            if first_record:
                first_record = False
                if fields and fields[0].lower() in HEADER_NAMES:
                    continue  # header row

            if len(fields) < FIELD_COUNT:
                raise EmployeeImportError(
                    f"第 {line_no} 行格式错误：字段缺失。"
                    "每行必须包含 姓名、工号、参与积分、工龄(月) 四个字段。"
                )
            if len(fields) > FIELD_COUNT:
                raise EmployeeImportError(
                    f"第 {line_no} 行格式错误：字段数量过多（应为 {FIELD_COUNT} 个）。"
                )

            name, employee_id, score_text, tenure_text = fields

            if not name:
                raise EmployeeImportError(f"第 {line_no} 行格式错误：姓名字段缺失。")
            if not employee_id:
                raise EmployeeImportError(f"第 {line_no} 行格式错误：工号字段缺失。")
            if not score_text:
                raise EmployeeImportError(f"第 {line_no} 行格式错误：参与积分字段缺失。")
            if not tenure_text:
                raise EmployeeImportError(f"第 {line_no} 行格式错误：工龄字段缺失。")

            if not EMPLOYEE_ID_PATTERN.fullmatch(employee_id):
                raise EmployeeImportError(
                    f"第 {line_no} 行格式错误：工号 '{employee_id}' 必须为至少2位的数字。"
                )
            if not INTEGER_PATTERN.fullmatch(score_text):
                raise EmployeeImportError(
                    f"第 {line_no} 行格式错误：参与积分 '{score_text}' 必须为非负整数。"
                )
            if not INTEGER_PATTERN.fullmatch(tenure_text):
                raise EmployeeImportError(
                    f"第 {line_no} 行格式错误：工龄 '{tenure_text}' 必须为非负整数（月）。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(
                    f"第 {line_no} 行数据错误：工号 '{employee_id}' 重复。"
                )
            seen_ids.add(employee_id)

            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": int(score_text),
                    "tenure": int(tenure_text),
                    "department": department_of(employee_id),
                }
            )

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        """Split a line by comma, tab, or whitespace (in that priority)."""
        line = line.replace("，", ",")
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def get_statistics(self):
        """Return summary statistics for the loaded list."""
        employees = self._employees
        total = len(employees)
        counts = Counter(e["department"] for e in employees)
        department_counts = dict(sorted(counts.items()))
        department_ratios = {
            dept: count / total for dept, count in department_counts.items()
        } if total else {}
        scores = [e["score"] for e in employees]
        return {
            "total": total,
            "department_counts": department_counts,
            "department_ratios": department_ratios,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / total) if total else 0.0,
        }

    def preview(self, order="descending", limit=10):
        """Return up to `limit` employees sorted by tenure.

        order: "ascending" or "descending".
        """
        reverse = order == "descending"
        ranked = sorted(self._employees, key=lambda e: e["tenure"], reverse=reverse)
        return [dict(e) for e in ranked[:limit]]

    def find_by_id(self, employee_id):
        """Return the employee with the exact ID, or None."""
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
