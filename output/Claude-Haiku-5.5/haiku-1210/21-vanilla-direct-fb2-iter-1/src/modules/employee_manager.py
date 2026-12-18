"""Employee list management: import, statistics, preview and query."""

import os
import re
from collections import Counter

from utils.file_utils import FileUtils
from utils.stats import department_of


class EmployeeImportError(ValueError):
    """Raised when the employee list file is missing, unreadable, or malformed."""


_SEPARATOR_PATTERN = re.compile(r"\s*[,，\t]\s*")
_INT_PATTERN = re.compile(r"^\d+$")
_HEADER_NAMES = {"name", "姓名"}


def format_employee_line(index: int, employee: dict) -> str:
    """Format one employee record as a single display line."""
    return (
        f"{index:>3}. {employee['name']} | {employee['employee_id']} | "
        f"dept {department_of(employee['employee_id'])} | "
        f"points {employee['score']} | tenure {employee['tenure']} months"
    )


class EmployeeManager:
    """Manages the employee list loaded from a CSV/text file."""

    FIELD_NAMES = ("姓名", "工号", "参与积分", "在职月数")
    PREVIEW_LIMIT = 10

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    @property
    def employees(self) -> list:
        """Shallow copy of the loaded employee records."""
        return list(self._employees)

    def is_loaded(self) -> bool:
        return bool(self._employees)

    # ------------------------------------------------------------------ import
    def load_from_file(self, path: str) -> int:
        """Import employees from a CSV/text file.

        Each line: name, employee ID, participation points (integer), tenure in months (integer).
        Fields may be separated by commas, Chinese commas or tabs (or whitespace if no
        separator is present). An optional header line (name,...) is skipped.
        On any error an EmployeeImportError with a Chinese message is raised and the
        previously loaded data is left unchanged.

        Returns the number of imported employees.
        """
        if not path or not os.path.isfile(path):
            raise EmployeeImportError("文件不存在或路径无效。")
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc

        employees = []
        seen_ids = set()
        first_line = True
        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_line:
                first_line = False
                if fields and fields[0].strip().lower() in _HEADER_NAMES:
                    continue
            record = self._parse_record(fields, lineno)
            if record["employee_id"] in seen_ids:
                raise EmployeeImportError(f"第{lineno}行：工号 {record['employee_id']} 重复。")
            seen_ids.add(record["employee_id"])
            employees.append(record)

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        self._employees = employees
        return len(employees)

    def _split_fields(self, line: str) -> list:
        if any(sep in line for sep in (",", "，", "\t")):
            return [field.strip() for field in _SEPARATOR_PATTERN.split(line)]
        return line.split()

    def _parse_record(self, fields: list, lineno: int) -> dict:
        if len(fields) < len(self.FIELD_NAMES):
            missing = self.FIELD_NAMES[len(fields):]
            raise EmployeeImportError(
                f"第{lineno}行格式错误：缺少字段（{'、'.join(missing)}）。"
            )
        if len(fields) > len(self.FIELD_NAMES):
            raise EmployeeImportError(
                f"第{lineno}行格式错误：字段数量超过{len(self.FIELD_NAMES)}个。"
            )
        for label, value in zip(self.FIELD_NAMES, fields):
            if not value:
                raise EmployeeImportError(f"第{lineno}行格式错误：'{label}'字段为空。")
        name, employee_id, score_text, tenure_text = fields
        if not _INT_PATTERN.match(score_text):
            raise EmployeeImportError(f"第{lineno}行格式错误：参与积分必须为非负整数。")
        if not _INT_PATTERN.match(tenure_text):
            raise EmployeeImportError(f"第{lineno}行格式错误：在职月数必须为非负整数。")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": int(score_text),
            "tenure": int(tenure_text),
        }

    # -------------------------------------------------------------- statistics
    def get_summary(self):
        """Return summary statistics, or None if no employees are loaded."""
        if not self._employees:
            return None
        total = len(self._employees)
        counts = Counter(department_of(e["employee_id"]) for e in self._employees)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_summary(self) -> None:
        summary = self.get_summary()
        if summary is None:
            print("尚未导入员工名单。")
            return
        print("\n========== 名单统计 ==========")
        print(f"员工总数：{summary['total']}")
        print("部门人数占比（工号前两位）：")
        for dept, info in summary["departments"].items():
            print(f"  部门 {dept}: {info['count']} 人 ({info['ratio'] * 100:.2f}%)")
        print("参与积分分布：")
        print(f"  最大值：{summary['score_max']}")
        print(f"  最小值：{summary['score_min']}")
        print(f"  平均值：{summary['score_avg']:.2f}")

    # ----------------------------------------------------------- preview/query
    def get_preview(self, descending: bool = True) -> list:
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[: self.PREVIEW_LIMIT]]

    def print_preview(self, descending: bool = True) -> None:
        if not self._employees:
            print("尚未导入员工名单。")
            return
        order = "降序" if descending else "升序"
        print(f"\n========== 名单预览（在职月数{order}，前{self.PREVIEW_LIMIT}条）==========")
        for index, employee in enumerate(self.get_preview(descending), start=1):
            print(format_employee_line(index, employee))

    def find_by_id(self, employee_id: str):
        """Precise lookup by employee ID. Returns a copy of the record or None."""
        key = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == key:
                return dict(employee)
        return None
