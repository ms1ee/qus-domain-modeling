"""Employee list import, statistics, preview and query."""

import os
import re
from collections import Counter


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


HEADER_KEYWORDS = ("name", "employee id", "employee_id", "id", "points", "tenure", "姓名", "工号", "积分", "工龄")


def get_department(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Loads and analyses employee records."""

    PREVIEW_LIMIT = 10
    ENCODINGS = ("utf-8-sig", "gbk")

    # ------------------------------------------------------------- import
    def load_from_file(self, path):
        """Load employees from a CSV/text file.

        Each record must contain: name, employee ID, participation points (int),
        length of employment in months (int). Fields may be separated by commas or tabs.
        Returns a list of employee dicts with keys: name, employee_id, score, tenure.
        """
        content = self._read(path)
        employees = []
        seen_ids = set()
        first_record = True

        for lineno, raw in enumerate(content.splitlines(), start=1):
            if not raw.strip():
                continue
            fields = [field.strip() for field in re.split(r"[,\t]", raw.strip())]
            if first_record:
                first_record = False
                if self._looks_like_header(fields):
                    continue
            employee = self._parse_fields(fields, lineno)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"导入终止：第{lineno}行工号 {employee['employee_id']} 重复。"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("导入终止：文件中没有有效的员工记录。")
        return employees

    def _read(self, path):
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"导入终止：文件不存在：{path}")
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError:
                continue
        raise EmployeeImportError("导入终止：无法识别文件编码，请使用 UTF-8 或 GBK 编码。")

    def _looks_like_header(self, fields):
        if len(fields) != 4:
            return False
        return any(field.lower() in HEADER_KEYWORDS for field in fields)

    def _parse_fields(self, fields, lineno):
        if len(fields) < 4:
            raise EmployeeImportError(
                f"导入终止：第{lineno}行缺少必要字段（姓名、工号、积分、工龄）。"
            )
        if len(fields) > 4:
            raise EmployeeImportError(
                f"导入终止：第{lineno}行格式错误，每行应仅包含姓名、工号、积分、工龄四个字段。"
            )
        name, employee_id, points, tenure = fields
        if not name or not employee_id or not points or not tenure:
            raise EmployeeImportError(f"导入终止：第{lineno}行存在缺失字段。")
        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeImportError(f"导入终止：第{lineno}行工号格式错误（前两位必须为数字）。")
        if not re.fullmatch(r"\d+", points):
            raise EmployeeImportError(f"导入终止：第{lineno}行积分必须为非负整数。")
        if not re.fullmatch(r"\d+", tenure):
            raise EmployeeImportError(f"导入终止：第{lineno}行工龄必须为非负整数（月）。")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": int(points),
            "tenure": int(tenure),
        }

    # ------------------------------------------------------------ statistics
    def compute_summary(self, employees):
        """Return total, department ratios and participation points statistics."""
        total = len(employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": 0,
                "score_min": 0,
                "score_avg": 0.0,
            }
        counts = Counter(get_department(e["employee_id"]) for e in employees)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    # --------------------------------------------------------------- preview
    def preview(self, employees, descending=False):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_LIMIT]

    def find_by_id(self, employees, employee_id):
        """Precise employee query by employee ID. Returns the record or None."""
        target = str(employee_id).strip()
        for employee in employees:
            if str(employee["employee_id"]) == target:
                return employee
        return None
