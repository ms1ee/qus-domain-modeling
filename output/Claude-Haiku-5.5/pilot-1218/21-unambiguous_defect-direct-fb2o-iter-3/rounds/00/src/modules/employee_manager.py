"""Employee list import, statistics, preview and query."""
import re

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported (message in Chinese)."""


HEADER_KEYWORDS = ("name", "employee", "姓名", "工号")
FIELD_SPLIT_PATTERN = re.compile(r"[,\t，]")


def get_department(employee_id):
    """Department is parsed from the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


def format_rows(rows):
    """Format a list of employee records as a text table."""
    if not rows:
        return "  (no records)"
    header = (f"{'#':>3}  {'Name':<12} {'Employee ID':<14} {'Dept':<6} "
              f"{'Points':>8} {'Tenure(m)':>10}")
    lines = [header, "-" * len(header)]
    for i, rec in enumerate(rows, 1):
        lines.append(
            f"{i:>3}  {rec['name']:<12} {rec['employee_id']:<14} "
            f"{get_department(rec['employee_id']):<6} {rec['score']:>8} {rec['tenure']:>10}"
        )
    return "\n".join(lines)


class EmployeeManager:
    """Holds the employee list and provides import and query operations."""

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    def has_data(self):
        return bool(self.employees)

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path):
        """Import a CSV/text file with fields: name, employee ID, points, tenure(months).

        Returns the number of imported records. Raises EmployeeImportError
        (Chinese message) if the file is missing or malformed.
        """
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, UnicodeDecodeError):
            raise EmployeeImportError(
                "错误：无法读取文件，导入已终止。请检查文件路径及编码（建议UTF-8或GBK）。"
            )

        data_lines = [(no, line.strip()) for no, line in enumerate(lines, 1) if line.strip()]
        if not data_lines:
            raise EmployeeImportError("错误：文件为空，导入已终止。")

        first_lower = data_lines[0][1].lower()
        if any(keyword in first_lower for keyword in HEADER_KEYWORDS):
            data_lines = data_lines[1:]
        if not data_lines:
            raise EmployeeImportError("错误：文件中没有员工数据，导入已终止。")

        records = []
        seen_ids = set()
        for line_no, line in data_lines:
            record = self._parse_line(line_no, line)
            if record["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"错误：第{line_no}行工号 {record['employee_id']} 重复，导入已终止。"
                )
            seen_ids.add(record["employee_id"])
            records.append(record)

        self.employees = records
        return len(records)

    @staticmethod
    def _parse_line(line_no, line):
        fields = [f.strip() for f in FIELD_SPLIT_PATTERN.split(line)]
        if len(fields) != 4:
            raise EmployeeImportError(
                f"错误：第{line_no}行字段数量不正确（应包含：姓名、工号、参与积分、工作年限），导入已终止。"
            )
        name, employee_id, score_raw, tenure_raw = fields
        if not name:
            raise EmployeeImportError(f"错误：第{line_no}行缺少姓名，导入已终止。")
        if not employee_id:
            raise EmployeeImportError(f"错误：第{line_no}行缺少工号，导入已终止。")
        if len(employee_id) < 2:
            raise EmployeeImportError(f"错误：第{line_no}行工号格式不正确，导入已终止。")
        if not re.fullmatch(r"\d+", score_raw):
            raise EmployeeImportError(
                f"错误：第{line_no}行参与积分缺失或不是非负整数，导入已终止。"
            )
        if not re.fullmatch(r"\d+", tenure_raw):
            raise EmployeeImportError(
                f"错误：第{line_no}行工作年限缺失或不是非负整数，导入已终止。"
            )
        return {
            "name": name,
            "employee_id": employee_id,
            "score": int(score_raw),
            "tenure": int(tenure_raw),
            "department": get_department(employee_id),
        }

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def summary(self):
        total = len(self.employees)
        if total == 0:
            return {"total": 0, "departments": {}, "score_max": 0,
                    "score_min": 0, "score_avg": 0.0}
        counts = {}
        for emp in self.employees:
            dept = get_department(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        departments = {
            dept: (counts[dept], counts[dept] / total) for dept in sorted(counts)
        }
        scores = [emp["score"] for emp in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_summary(self):
        s = self.summary()
        lines = [
            "--- Employee List Summary ---",
            f"Total employees: {s['total']}",
            "Department headcount ratios (by first 2 digits of employee ID):",
        ]
        for dept, (count, ratio) in s["departments"].items():
            lines.append(f"  Dept {dept}: {count} ({ratio * 100:.2f}%)")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {s['score_max']}")
        lines.append(f"  Minimum: {s['score_min']}")
        lines.append(f"  Average: {s['score_avg']:.2f}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview(self, order="asc", limit=10):
        """Return top records sorted by length of employment."""
        reverse = (order == "desc")
        return sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)[:limit]

    def find_by_id(self, employee_id):
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None
