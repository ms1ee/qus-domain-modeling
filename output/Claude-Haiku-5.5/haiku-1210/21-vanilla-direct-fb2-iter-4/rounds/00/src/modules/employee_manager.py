"""Employee list import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


HEADER_NAMES = {"name", "姓名"}


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


def get_department(employee_id: str) -> str:
    """Department code is the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> int:
        """
        Import employees from a CSV/TXT file.

        Each record: name, employee ID, participation points (int), length of employment in months (int).
        Fields may be separated by commas or tabs. An optional header line is skipped.
        On any error an EmployeeImportError (Chinese message) is raised and the
        previously loaded list is left unchanged.
        """
        lines = self._file_utils.read_lines(path)
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split(line)
            if first_record:
                first_record = False
                if fields and fields[0].strip().lower() in HEADER_NAMES:
                    continue
            employee = self._parse_fields(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行：工号 {employee['employee_id']} 重复。"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")

        self.employees = employees
        return len(employees)

    @staticmethod
    def _split(line: str) -> list:
        separator = "\t" if "\t" in line else ","
        return [part.strip() for part in line.split(separator)]

    def _parse_fields(self, fields: list, line_no: int) -> dict:
        if len(fields) != 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：每行必须包含4个字段（姓名、工号、参与积分、工作年限），"
                f"实际为{len(fields)}个字段。"
            )
        name, employee_id, score_text, tenure_text = fields
        labels = [
            ("姓名", name),
            ("工号", employee_id),
            ("参与积分", score_text),
            ("工作年限", tenure_text),
        ]
        missing = [label for label, value in labels if not value]
        if missing:
            raise EmployeeImportError(f"第{line_no}行缺少字段：{'、'.join(missing)}。")

        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeImportError(
                f"第{line_no}行工号格式错误：工号前两位必须为数字（用于识别部门）。"
            )

        score = self._parse_non_negative_int(score_text, "参与积分", line_no)
        tenure = self._parse_non_negative_int(tenure_text, "工作年限", line_no)
        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_non_negative_int(text: str, label: str, line_no: int) -> int:
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行{label}格式错误：必须为整数。")
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行{label}格式错误：不能为负数。")
        return value

    # -------------------------------------------------------------- statistics
    def summary_lines(self) -> list:
        """Summary statistics: total headcount, department ratios, points distribution."""
        if not self.employees:
            return ["No employee data loaded."]
        total = len(self.employees)
        counts = Counter(get_department(e["employee_id"]) for e in self.employees)
        scores = [e["score"] for e in self.employees]

        lines = [
            f"Total number of people: {total}",
            "Department headcount ratios:",
        ]
        for dept in sorted(counts):
            lines.append(
                f"  Department {dept}: {counts[dept]} ({counts[dept] / total:.2%})"
            )
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {max(scores)}")
        lines.append(f"  Minimum: {min(scores)}")
        lines.append(f"  Average: {sum(scores) / total:.2f}")
        return lines

    # ----------------------------------------------------------- preview/query
    def preview(self, order: str = "asc") -> list:
        """Top 10 records sorted by length of employment ('asc' or 'desc')."""
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(
            self.employees, key=lambda e: e["tenure"], reverse=(order == "desc")
        )
        return ordered[: self.PREVIEW_SIZE]

    def query(self, employee_id: str):
        """Precise query by employee ID. Returns the employee dict or None."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
