"""Employee list import, statistics, preview and query."""

import csv
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


class EmployeeManager:
    """Manages the employee list imported from a CSV/text file.

    Expected record format (one employee per line):
        name, employee_id, participation_points(int), tenure_months(int)
    Fields may be separated by commas (ASCII or full-width), tabs or spaces.
    A header line (e.g. "name,id,score,tenure") is skipped automatically.
    """

    HEADER_FIRST_FIELDS = {"name", "姓名"}
    FIELD_COUNT = 4

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> list:
        """Import the employee list from a file. Raises EmployeeImportError on failure."""
        path = path.strip().strip('"').strip("'")
        if not self._file_utils.file_exists(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            lines = self._file_utils.read_text_lines(path)
        except (OSError, ValueError):
            raise EmployeeImportError("无法读取文件，请确认文件编码为UTF-8或GBK。")
        self.employees = self.parse_lines(lines)
        return self.employees

    def parse_lines(self, lines: list) -> list:
        """Parse raw text lines into a list of employee dictionaries."""
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue

            fields = self._split_fields(line, line_no)
            if first_record:
                first_record = False
                if self._is_header(fields):
                    continue

            employee = self._parse_record(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行：工号 {employee['employee_id']} 重复。")
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    def _split_fields(self, line: str, line_no: int) -> list:
        line = line.replace("，", ",")
        try:
            if "," in line:
                fields = next(csv.reader([line]))
            elif "\t" in line:
                fields = line.split("\t")
            else:
                fields = line.split()
        except csv.Error:
            raise EmployeeImportError(f"第{line_no}行格式错误。")

        fields = [field.strip() for field in fields]
        while fields and fields[-1] == "":
            fields.pop()
        return fields

    def _is_header(self, fields: list) -> bool:
        return bool(fields) and fields[0].lower() in self.HEADER_FIRST_FIELDS

    def _parse_record(self, fields: list, line_no: int) -> dict:
        if len(fields) < self.FIELD_COUNT:
            raise EmployeeImportError(
                f"第{line_no}行字段缺失：需要姓名、工号、参与积分、工龄4个字段，"
                f"实际只有{len(fields)}个字段。")
        if len(fields) > self.FIELD_COUNT:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：字段过多，应为4个字段，实际为{len(fields)}个。")

        name, employee_id, score_text, tenure_text = fields

        if not name:
            raise EmployeeImportError(f"第{line_no}行：姓名为空。")
        if not employee_id:
            raise EmployeeImportError(f"第{line_no}行：工号为空。")
        if len(employee_id) < 2:
            raise EmployeeImportError(f"第{line_no}行：工号至少需要2位（用于识别部门）。")

        score = self._parse_int(score_text, line_no, "参与积分")
        tenure = self._parse_int(tenure_text, line_no, "工龄（月）")
        if score < 0 or tenure < 0:
            raise EmployeeImportError(f"第{line_no}行：参与积分和工龄不能为负数。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    def _parse_int(self, text: str, line_no: int, field_name: str) -> int:
        try:
            return int(text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行：{field_name}必须为整数，实际为“{text}”。")

    # -------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee_id: str) -> str:
        """Department code is the first 2 digits/characters of the employee ID."""
        return employee_id[:2]

    def get_statistics(self) -> dict:
        """Return total headcount, department ratios and points distribution."""
        if not self.employees:
            raise ValueError("尚未导入员工名单。")

        total = len(self.employees)
        counter = Counter(self.department_of(e["employee_id"]) for e in self.employees)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counter.items())
        }
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    # ----------------------------------------------------------- preview/query
    def preview_by_tenure(self, descending: bool = True, limit: int = 10) -> list:
        """Return up to `limit` records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[:limit]]

    def find_by_id(self, employee_id: str):
        """Return the employee with the exact ID, or None if not found."""
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
