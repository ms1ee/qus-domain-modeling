"""Employee list import, statistics, preview and query."""

from utils.file_utils import FileUtils


class ImportFormatError(Exception):
    """Raised when an employee list is missing fields or malformed."""


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10
    FIELD_COUNT = 4

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    def has_employees(self):
        return bool(self.employees)

    def import_file(self, path):
        """Import employees from a CSV/text file.

        Supported separators: comma, tab, or whitespace.
        Expected fields per line: name, employee ID, participation points, tenure (months).
        Returns the number of imported employees.
        """
        try:
            lines = self._file_utils.read_text_lines(path)
        except FileNotFoundError:
            raise ImportFormatError(f"文件不存在：{path}")
        except (OSError, ValueError) as exc:
            raise ImportFormatError(f"无法读取文件：{exc}")

        employees = self.parse_lines(lines)
        self.employees = employees
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw text lines into employee dictionaries."""
        employees = []
        seen_ids = set()
        first_record_checked = False

        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            if not first_record_checked:
                first_record_checked = True
                if self._is_header(line):
                    continue

            fields = self._split_fields(line)
            if len(fields) < self.FIELD_COUNT:
                raise ImportFormatError(
                    f"第{line_no}行字段缺失：应包含姓名、工号、参与积分、工龄4个字段，"
                    f"实际仅有{len(fields)}个字段。"
                )
            if len(fields) > self.FIELD_COUNT:
                raise ImportFormatError(
                    f"第{line_no}行格式错误：应包含4个字段，实际为{len(fields)}个字段。"
                )

            name, employee_id, score_text, tenure_text = fields

            if not name:
                raise ImportFormatError(f"第{line_no}行姓名字段缺失。")

            if not employee_id or len(employee_id) < 2 or not employee_id.isdigit():
                raise ImportFormatError(f"第{line_no}行工号格式错误（需为至少2位数字）。")

            if employee_id in seen_ids:
                raise ImportFormatError(f"第{line_no}行工号重复：{employee_id}。")

            score = self._parse_non_negative_int(score_text)
            if score is None:
                raise ImportFormatError(f"第{line_no}行参与积分格式错误（需为非负整数）。")

            tenure = self._parse_non_negative_int(tenure_text)
            if tenure is None:
                raise ImportFormatError(f"第{line_no}行工龄格式错误（需为非负整数月数）。")

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise ImportFormatError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def get_department(employee_id):
        """Department code is the first 2 digits of the employee ID."""
        return str(employee_id)[:2]

    def get_statistics(self):
        """Return summary statistics for the loaded employees."""
        total = len(self.employees)
        counts = {}
        for emp in self.employees:
            dept = self.get_department(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1

        departments = {
            dept: (count, count / total) for dept, count in sorted(counts.items())
        } if total else {}

        scores = [emp["score"] for emp in self.employees]
        if scores:
            score_max = max(scores)
            score_min = min(scores)
            score_avg = sum(scores) / len(scores)
        else:
            score_max = score_min = score_avg = 0

        return {
            "total": total,
            "departments": departments,
            "score_max": score_max,
            "score_min": score_min,
            "score_avg": score_avg,
        }

    def preview(self, descending=True):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    @staticmethod
    def _split_fields(line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _is_header(line):
        lower = line.lower()
        has_name = "name" in lower or "姓名" in line
        has_id = "id" in lower or "工号" in line
        return has_name and has_id

    @staticmethod
    def _parse_non_negative_int(text):
        try:
            value = int(text)
        except (TypeError, ValueError):
            return None
        return value if value >= 0 else None
