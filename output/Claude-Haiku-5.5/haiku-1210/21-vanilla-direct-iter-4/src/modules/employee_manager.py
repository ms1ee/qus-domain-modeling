"""Employee list import, statistics, preview and query."""

import re

from utils.file_utils import FileUtils


INTEGER_PATTERN = re.compile(r"^\d+$")
HEADER_KEYWORDS = ("name", "姓名")


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported. The message is in Chinese."""


def get_department(employee_id):
    """Department is derived from the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Manages the loaded employee list."""

    PREVIEW_LIMIT = 10

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    @property
    def employees(self):
        return list(self._employees)

    def import_file(self, path):
        """Import employees from a CSV/text file.

        Expected fields per line: name, employee ID, participation points (int),
        length of employment in months (int). Returns the imported list.
        Raises EmployeeImportError (Chinese message) on any failure.
        """
        try:
            lines = self._file_utils.read_text_lines(path)
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件 '{path}'：{exc}。导入已终止。") from exc
        employees = self.parse_lines(lines)
        self._employees = employees
        return list(employees)

    def parse_lines(self, lines):
        employees = []
        seen_ids = set()
        first_row = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = [field.strip() for field in re.split(r"[,\t]", line)]
            if first_row:
                first_row = False
                if len(fields) == 4 and any(
                    keyword in fields[0].lower() for keyword in HEADER_KEYWORDS
                ):
                    continue  # optional header row

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：每行必须包含 姓名、员工编号、参与积分、工龄(月) "
                    f"四个字段，当前为 {len(fields)} 个字段。导入已终止。"
                )
            name, employee_id, score_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少姓名字段。导入已终止。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行缺少员工编号字段。导入已终止。")
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{line_no}行员工编号格式错误：前两位必须为数字（用于部门划分）。导入已终止。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行员工编号 '{employee_id}' 重复。导入已终止。")
            if not score_text:
                raise EmployeeImportError(f"第{line_no}行缺少参与积分字段。导入已终止。")
            if not INTEGER_PATTERN.match(score_text):
                raise EmployeeImportError(f"第{line_no}行参与积分格式错误：必须为非负整数。导入已终止。")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行缺少工龄字段。导入已终止。")
            if not INTEGER_PATTERN.match(tenure_text):
                raise EmployeeImportError(f"第{line_no}行工龄格式错误：必须为非负整数（月）。导入已终止。")

            seen_ids.add(employee_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": int(score_text),
                    "tenure": int(tenure_text),
                }
            )

        if not employees:
            raise EmployeeImportError("员工名单为空，未找到有效记录。导入已终止。")
        return employees

    def get_statistics(self):
        if not self._employees:
            raise ValueError("No employees loaded.")
        total = len(self._employees)
        counts = {}
        for employee in self._employees:
            dept = get_department(employee["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        scores = [employee["score"] for employee in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_statistics(self):
        stats = self.get_statistics()
        print("\n=== Employee Statistics ===")
        print(f"Total number of people: {stats['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for dept, info in stats["departments"].items():
            print(f"  Department {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    def preview(self, ascending=False):
        """Return up to 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[: self.PREVIEW_LIMIT]

    def print_preview(self, ascending=False):
        records = self.preview(ascending=ascending)
        order_text = "ascending" if ascending else "descending"
        print(f"\n=== Preview (top {self.PREVIEW_LIMIT} by tenure, {order_text}) ===")
        self._print_table(records)

    def query_by_id(self, employee_id):
        for employee in self._employees:
            if employee["employee_id"] == str(employee_id).strip():
                return dict(employee)
        return None

    @staticmethod
    def _print_table(records):
        header = f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':<10}{'Tenure(m)':<10}"
        print(header)
        print("-" * len(header))
        for index, employee in enumerate(records, start=1):
            print(
                f"{index:<5}{employee['name']:<16}{employee['employee_id']:<14}"
                f"{get_department(employee['employee_id']):<6}{employee['score']:<10}"
                f"{employee['tenure']:<10}"
            )
