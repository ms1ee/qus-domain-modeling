"""Employee list import, statistics, preview and query."""

import re

from utils.file_utils import FileUtils

HEADER_NAMES = {"name", "姓名"}
EMPLOYEE_ID_PATTERN = re.compile(r"^\d{2}")


class ImportTerminatedError(Exception):
    """Raised when the employee list import fails. The message is in Chinese."""


class EmployeeManager:
    """Manages the employee list loaded from a CSV/text file.

    Each employee is a dict with keys:
        name (str), employee_id (str), score (int), tenure (int)
    """

    def __init__(self):
        self.employees: list[dict] = []
        self.file_utils = FileUtils()

    @staticmethod
    def get_department(employee_id: str) -> str:
        """Department code is the first 2 digits of the employee ID."""
        return str(employee_id)[:2]

    # ------------------------------------------------------------------ import
    def load_from_file(self, path: str) -> int:
        """Load employees from a CSV/text file. Returns the number of records.

        File format: name, employee ID, participation points (integer),
        length of employment in months (integer). Fields may be separated by
        commas, tabs or whitespace. A header line is optional.
        """
        try:
            lines = self.file_utils.read_text_lines(path)
        except OSError as exc:
            raise ImportTerminatedError(f"导入失败：无法读取文件 '{path}'（{exc}），导入已终止。")

        employees: list[dict] = []
        seen_ids: set[str] = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)
            if first_data_line:
                first_data_line = False
                if fields and fields[0].strip().lower() in HEADER_NAMES:
                    continue

            employee = self._parse_record(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise self._error(line_no, f"工号 {employee['employee_id']} 重复")
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise ImportTerminatedError("导入失败：文件中没有有效的员工记录，导入已终止。")

        self.employees = employees
        return len(employees)

    @staticmethod
    def _split_fields(line: str) -> list[str]:
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _error(line_no: int, reason: str) -> ImportTerminatedError:
        return ImportTerminatedError(f"导入失败：第{line_no}行格式错误（{reason}），导入已终止。")

    def _parse_record(self, fields: list[str], line_no: int) -> dict:
        if len(fields) != 4:
            raise self._error(
                line_no,
                f"需要4个字段（姓名、工号、参与积分、司龄月数），实际为{len(fields)}个字段",
            )
        name, employee_id, score_text, tenure_text = fields
        if not name:
            raise self._error(line_no, "姓名字段缺失")
        if not employee_id:
            raise self._error(line_no, "工号字段缺失")
        if not EMPLOYEE_ID_PATTERN.match(employee_id):
            raise self._error(line_no, "工号前两位必须为数字")
        if not score_text:
            raise self._error(line_no, "参与积分字段缺失")
        if not tenure_text:
            raise self._error(line_no, "司龄月数字段缺失")
        try:
            score = int(score_text)
        except ValueError:
            raise self._error(line_no, "参与积分必须为整数")
        if score < 0:
            raise self._error(line_no, "参与积分不能为负数")
        try:
            tenure = int(tenure_text)
        except ValueError:
            raise self._error(line_no, "司龄月数必须为整数")
        if tenure < 0:
            raise self._error(line_no, "司龄月数不能为负数")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    # ------------------------------------------------------------- statistics
    def compute_statistics(self) -> dict:
        """Summary statistics: total, department ratios, points max/min/average."""
        total = len(self.employees)
        if total == 0:
            return {
                "total": 0,
                "departments": [],
                "score_max": None,
                "score_min": None,
                "score_avg": None,
            }
        counts: dict[str, int] = {}
        for employee in self.employees:
            dept = self.get_department(employee["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        departments = [
            {"department": dept, "count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        ]
        scores = [employee["score"] for employee in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": round(sum(scores) / total, 2),
        }

    # ---------------------------------------------------------- preview/query
    def preview(self, order: str = "asc", limit: int = 10) -> list[dict]:
        """Top records sorted by length of employment (ascending or descending)."""
        descending = order == "desc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id: str) -> dict | None:
        """Exact employee query by employee ID."""
        key = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == key:
                return employee
        return None
