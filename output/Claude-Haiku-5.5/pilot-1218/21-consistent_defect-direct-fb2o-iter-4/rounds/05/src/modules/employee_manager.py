"""Employee list import, statistics, preview and query."""

import os

from utils.file_utils import FileUtils
from utils.stats import department_of, mean


class EmployeeImportError(Exception):
    """Raised when the employee file is missing or malformed."""


class EmployeeManager:
    """Manages the in-memory employee list.

    Each employee is a dict with keys: name, employee_id, score, tenure.
    """

    FIELD_COUNT = 4
    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []

    @property
    def employees(self):
        return list(self._employees)

    def has_data(self):
        return bool(self._employees)

    # ----- import -------------------------------------------------------
    def import_file(self, path):
        """Import a CSV/text file. Returns the number of imported employees."""
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        text = self._file_utils.read_text(path)
        self._employees = self.parse_text(text)
        return len(self._employees)

    def parse_text(self, text):
        employees = []
        first_record = True
        for lineno, raw in enumerate(text.splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = self._split_fields(line)
            if first_record:
                first_record = False
                if parts and parts[0].lower() in ("name", "姓名"):
                    continue  # header line
            employees.append(self._parse_record(parts, lineno))
        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        line = line.replace("，", ",")
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [p.strip() for p in parts]

    def _parse_record(self, parts, lineno):
        if len(parts) != self.FIELD_COUNT:
            raise EmployeeImportError(
                f"第{lineno}行格式错误：应包含姓名、工号、参与积分、任职月数四个字段，"
                f"实际为{len(parts)}个字段。"
            )
        name, employee_id, score_s, tenure_s = parts
        if not name:
            raise EmployeeImportError(f"第{lineno}行缺少姓名字段。")
        if not employee_id:
            raise EmployeeImportError(f"第{lineno}行缺少工号字段。")
        if not score_s:
            raise EmployeeImportError(f"第{lineno}行缺少参与积分字段。")
        if not tenure_s:
            raise EmployeeImportError(f"第{lineno}行缺少任职月数字段。")
        score = self._parse_int(score_s, lineno, "参与积分")
        tenure = self._parse_int(tenure_s, lineno, "任职月数")
        if tenure < 0:
            raise EmployeeImportError(f"第{lineno}行任职月数不能为负数。")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_int(value, lineno, field):
        try:
            return int(value)
        except ValueError:
            raise EmployeeImportError(f"第{lineno}行{field}必须为整数，实际为“{value}”。")

    # ----- statistics ---------------------------------------------------
    def statistics(self):
        emps = self._employees
        total = len(emps)
        counts = {}
        for e in emps:
            dept = department_of(e["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        departments = {d: (c, c / total) for d, c in counts.items()}
        scores = [e["score"] for e in emps]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": mean(scores),
        }

    # ----- preview / query ---------------------------------------------
    def preview(self, order="asc"):
        reverse = order == "desc"
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=reverse)
        return ordered[: self.PREVIEW_SIZE]

    def query_by_id(self, employee_id):
        target = str(employee_id).strip()
        for e in self._employees:
            if e["employee_id"] == target:
                return e
        return None
