"""Employee list import, statistics, preview and query."""

import re
from collections import Counter
from datetime import datetime

_FIELD_PATTERN = re.compile(r"[,\t;]")
PREVIEW_SIZE = 10


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


def _is_int(text):
    try:
        int(text)
        return True
    except ValueError:
        return False


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self):
        self._employees = []
        self._source_path = None
        self._imported_at = None

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def employees(self):
        return [dict(e) for e in self._employees]

    @property
    def source_path(self):
        return self._source_path

    @property
    def imported_at(self):
        return self._imported_at

    def is_loaded(self):
        return bool(self._employees)

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path):
        """Import a CSV/TXT file. Returns the number of imported employees."""
        content = self._read_file(path)
        employees = self.parse_text(content)
        self._employees = employees
        self._source_path = path
        self._imported_at = datetime.now()
        return len(employees)

    @staticmethod
    def _read_file(path):
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except FileNotFoundError:
                raise EmployeeImportError(f"文件不存在：{path}")
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                raise EmployeeImportError(f"无法读取文件：{exc}")
        raise EmployeeImportError("文件编码无法识别，请使用 UTF-8 或 GBK 编码")

    @staticmethod
    def parse_text(content):
        """Parse list content. Each row: name, employee ID, points, tenure months."""
        employees = []
        seen_ids = set()
        first_data_line = True
        for line_no, raw in enumerate(content.splitlines(), start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = [part.strip() for part in _FIELD_PATTERN.split(line)]

            if first_data_line:
                first_data_line = False
                # Optional header row: non-numeric points and tenure columns.
                if len(fields) == 4 and not _is_int(fields[2]) and not _is_int(fields[3]):
                    continue

            if len(fields) != 4 or any(field == "" for field in fields):
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：每行必须包含姓名、工号、参与积分、在职月数四个字段，"
                    "且字段不能缺失"
                )

            name, employee_id, points_text, tenure_text = fields
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号前两位必须为数字（用于部门划分）"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{employee_id}")

            points = EmployeeManager._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = EmployeeManager._parse_non_negative_int(tenure_text, line_no, "在职月数")

            seen_ids.add(employee_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": points,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise EmployeeImportError("名单中没有有效的员工记录")
        return employees

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_label):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行{field_label}格式错误：必须为整数")
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行{field_label}不能为负数")
        return value

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def statistics(self):
        """Return summary statistics for the loaded list."""
        if not self._employees:
            raise ValueError("请先导入员工名单")
        total = len(self._employees)
        counts = Counter(emp["employee_id"][:2] for emp in self._employees)
        departments = [
            {"code": code, "headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        ]
        points = [emp["score"] for emp in self._employees]
        return {
            "total": total,
            "departments": departments,
            "points_max": max(points),
            "points_min": min(points),
            "points_avg": sum(points) / total,
        }

    # ------------------------------------------------------------------
    # Preview and query
    # ------------------------------------------------------------------
    def preview(self, order="desc"):
        """Return the top 10 records sorted by length of employment."""
        if not self._employees:
            raise ValueError("请先导入员工名单")
        if order not in ("asc", "desc"):
            raise ValueError("排序方式只能为 asc 或 desc")
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return [dict(e) for e in ordered[:PREVIEW_SIZE]]

    def query(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = (employee_id or "").strip()
        for emp in self._employees:
            if emp["employee_id"] == target:
                return dict(emp)
        return None
