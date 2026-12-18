"""Employee list import, summary statistics, preview and query."""

from datetime import datetime

from utils.console import format_table

PREVIEW_LIMIT = 10

HEADER_KEYWORDS = {
    "name", "employee_id", "employeeid", "employee id", "id",
    "points", "participation_points", "tenure", "months",
    "length_of_employment", "姓名", "工号", "员工编号", "参与积分",
    "积分", "工龄", "司龄",
}


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported. The message is in Chinese."""


def department_code(employee_id: str) -> str:
    """Department code is the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeListManager:
    """Imports and manages the employee list."""

    def __init__(self):
        self.employees: list = []
        self.source_file = None
        self.imported_at = None

    def import_file(self, path: str) -> int:
        """Import a CSV/text employee file. Returns number of imported records."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except FileNotFoundError:
            raise EmployeeImportError(f"导入失败：文件不存在（{path}），导入已终止。")
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件（{exc}），导入已终止。")

        records = self.parse_lines(lines)
        self.employees = records
        self.source_file = path
        self.imported_at = datetime.now()
        return len(records)

    def parse_lines(self, lines: list) -> list:
        """Parse text lines into employee records. Fields: name, employee ID, points, tenure months."""
        records = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)

            if first_data_line:
                first_data_line = False
                if self._is_header(fields):
                    continue

            if len(fields) != 4:
                raise self._error(
                    line_no,
                    f"字段数量错误，应包含4个字段（姓名、工号、参与积分、工龄月数），实际为{len(fields)}个",
                )

            name, employee_id, points_text, tenure_text = fields
            if not name:
                raise self._error(line_no, "缺少姓名")
            if not employee_id:
                raise self._error(line_no, "缺少工号")
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise self._error(line_no, f"工号格式错误（{employee_id}），工号前两位必须为数字")
            if employee_id in seen_ids:
                raise self._error(line_no, f"工号重复（{employee_id}）")
            if not points_text:
                raise self._error(line_no, "缺少参与积分")
            points = self._parse_non_negative_int(points_text, line_no, "参与积分")
            if not tenure_text:
                raise self._error(line_no, "缺少工龄（月数）")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄（月数）")

            seen_ids.add(employee_id)
            records.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not records:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录，导入已终止。")
        return records

    def get_summary(self) -> dict:
        """Compute total, department headcount ratios and participation points statistics."""
        total = len(self.employees)
        counts = {}
        for emp in self.employees:
            code = department_code(emp["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        departments = [
            {"code": code, "headcount": count, "ratio": count / total}
            for code, count in sorted(counts.items())
        ]
        points = [emp["score"] for emp in self.employees]
        return {
            "total": total,
            "departments": departments,
            "max_points": max(points) if points else 0,
            "min_points": min(points) if points else 0,
            "avg_points": (sum(points) / total) if total else 0.0,
        }

    def format_summary(self) -> str:
        """Return a human-readable summary text."""
        summary = self.get_summary()
        rows = [
            [d["code"], d["headcount"], f"{d['ratio'] * 100:.2f}%"]
            for d in summary["departments"]
        ]
        lines = [
            f"Total people: {summary['total']}",
            "Department headcount ratios:",
            format_table(["Department", "Headcount", "Ratio"], rows),
            (
                f"Participation points - max: {summary['max_points']}, "
                f"min: {summary['min_points']}, average: {summary['avg_points']:.2f}"
            ),
        ]
        return "\n".join(lines)

    def preview(self, descending: bool = False, limit: int = PREVIEW_LIMIT) -> list:
        """Return top records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def find_by_id(self, employee_id: str):
        """Return the employee with the exact employee ID, or None."""
        target = employee_id.strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    @staticmethod
    def _split_fields(line: str) -> list:
        line = line.replace("，", ",")
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _is_header(fields: list) -> bool:
        return any(field.strip().lower() in HEADER_KEYWORDS for field in fields)

    @staticmethod
    def _error(line_no: int, message: str) -> EmployeeImportError:
        return EmployeeImportError(f"导入失败（第{line_no}行）：{message}，导入已终止。")

    def _parse_non_negative_int(self, text: str, line_no: int, label: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise self._error(line_no, f"{label}必须为整数（实际为“{text}”）")
        if value < 0:
            raise self._error(line_no, f"{label}必须为非负整数（实际为{value}）")
        return value
