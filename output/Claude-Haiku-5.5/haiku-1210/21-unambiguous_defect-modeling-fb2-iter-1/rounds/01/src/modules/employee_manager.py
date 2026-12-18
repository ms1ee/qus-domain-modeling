"""Employee list import, statistics, preview and query."""

import datetime
import re

from utils.file_utils import FileUtils


class EmployeeManager:
    """Manages the imported employee list."""

    HEADER_NAMES = {"name", "姓名"}
    PREVIEW_LIMIT = 10

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []
        self.source_file_path = None
        self.imported_at = None

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path):
        """Import employees from a CSV/TXT file. Returns the number imported.

        Raises ValueError (with a Chinese message) if the format is wrong.
        """
        lines = self._file_utils.read_lines(path)
        employees = self.parse_lines(lines)
        self.employees = employees
        self.source_file_path = path
        self.imported_at = datetime.datetime.now()
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw text lines into employee dictionaries."""
        employees = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            if "\t" in line:
                fields = [f.strip() for f in line.split("\t")]
            else:
                fields = [f.strip() for f in line.split(",")]

            if first_data_line:
                first_data_line = False
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue

            if len(fields) != 4:
                raise ValueError(
                    f"第{line_no}行格式错误：每行必须包含姓名、工号、参与积分、在职月数四个字段，"
                    f"当前共{len(fields)}个字段。导入已终止。"
                )

            name, employee_id, points_text, tenure_text = fields

            if not name:
                raise ValueError(f"第{line_no}行缺少姓名字段。导入已终止。")
            if not employee_id:
                raise ValueError(f"第{line_no}行缺少工号字段。导入已终止。")
            if not points_text:
                raise ValueError(f"第{line_no}行缺少参与积分字段。导入已终止。")
            if not tenure_text:
                raise ValueError(f"第{line_no}行缺少在职月数字段。导入已终止。")

            if not (len(employee_id) >= 2 and employee_id[:2].isdigit()):
                raise ValueError(
                    f"第{line_no}行工号格式错误：工号前两位必须为数字（用于识别部门）。导入已终止。"
                )

            points = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "在职月数")

            if employee_id in seen_ids:
                raise ValueError(f"第{line_no}行工号 {employee_id} 重复。导入已终止。")
            seen_ids.add(employee_id)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise ValueError("名单为空，未导入任何员工记录。")
        return employees

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_name):
        if not re.fullmatch(r"\d+", text):
            raise ValueError(
                f"第{line_no}行{field_name}格式错误：必须为非负整数，当前值为“{text}”。导入已终止。"
            )
        return int(text)

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    @staticmethod
    def department_code(employee):
        return employee["employee_id"][:2]

    def summary(self):
        """Return summary statistics as a dictionary."""
        total = len(self.employees)
        if total == 0:
            return {
                "total_people": 0,
                "max_points": 0,
                "min_points": 0,
                "average_points": 0.0,
                "departments": [],
            }

        scores = [e["score"] for e in self.employees]
        counts = {}
        for employee in self.employees:
            code = self.department_code(employee)
            counts[code] = counts.get(code, 0) + 1

        departments = [
            {"code": code, "headcount": counts[code], "ratio": counts[code] / total}
            for code in sorted(counts)
        ]
        return {
            "total_people": total,
            "max_points": max(scores),
            "min_points": min(scores),
            "average_points": sum(scores) / total,
            "departments": departments,
        }

    def format_summary(self):
        stats = self.summary()
        lines = ["=== Employee List Summary ==="]
        if self.source_file_path:
            lines.append(f"Source file: {self.source_file_path}")
        if self.imported_at:
            lines.append(f"Imported at: {self.imported_at.strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"Total people: {stats['total_people']}")
        lines.append("Department headcount ratios (department = first 2 digits of employee ID):")
        if not stats["departments"]:
            lines.append("  (no data)")
        for dept in stats["departments"]:
            lines.append(
                f"  Dept {dept['code']}: {dept['headcount']} people ({dept['ratio'] * 100:.2f}%)"
            )
        lines.append(
            "Participation points: "
            f"max {stats['max_points']}, min {stats['min_points']}, "
            f"average {stats['average_points']:.2f}"
        )
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview(self, order="desc"):
        """Return the top 10 records sorted by length of employment."""
        order = order.lower()
        if order not in ("asc", "desc"):
            raise ValueError("Sort order must be 'asc' or 'desc'.")
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ordered[: self.PREVIEW_LIMIT]

    def query_by_id(self, employee_id):
        """Return the employee with the exact ID, or None."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None

    @staticmethod
    def format_employee_rows(employees):
        lines = []
        for index, employee in enumerate(employees, start=1):
            lines.append(
                f"{index:>2}. {employee['name']} | ID: {employee['employee_id']} | "
                f"Dept: {employee['employee_id'][:2]} | Points: {employee['score']} | "
                f"Tenure: {employee['tenure']} months"
            )
        return "\n".join(lines) if lines else "(no records)"
