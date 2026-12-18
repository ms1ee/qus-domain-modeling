"""Employee list management: import, statistics, preview and query."""

from collections import Counter

from utils.console import format_table
from utils.file_utils import FileUtils


class ImportFailure(Exception):
    """Raised when an employee list cannot be imported. The message is in Chinese."""


class EmployeeManager:
    """Manages the employee list used by the lottery."""

    PREVIEW_SIZE = 10
    HEADER_NAMES = ("name", "姓名")

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    @staticmethod
    def get_department(employee_id):
        """Department is parsed from the first 2 characters of the employee ID."""
        return employee_id[:2]

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_from_file(self, path):
        """Import a CSV/text file with fields: name, employee ID, points, tenure (months).

        Returns the number of imported records. Raises ImportFailure on any
        missing field or format error; in that case the current list is left unchanged.
        """
        lines = self._file_utils.read_text_lines(path)
        records = []
        seen_ids = set()
        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.replace("\ufeff", "").strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if line_no == 1 and self._is_header(fields):
                continue
            record = self._parse_record(fields, line_no)
            if record["employee_id"] in seen_ids:
                raise ImportFailure(f"第{line_no}行: 工号 {record['employee_id']} 重复")
            seen_ids.add(record["employee_id"])
            records.append(record)

        if not records:
            raise ImportFailure("文件中没有有效的员工记录")
        self.employees = records
        return len(records)

    @staticmethod
    def _split_fields(line):
        line = line.replace("，", ",")
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _is_header(self, fields):
        return bool(fields) and fields[0].lower() in self.HEADER_NAMES

    def _parse_record(self, fields, line_no):
        if len(fields) < 4 or any(not field for field in fields[:4]):
            raise ImportFailure(f"第{line_no}行: 字段缺失，应包含 姓名、工号、参与积分、司龄(月)")
        if len(fields) != 4:
            raise ImportFailure(
                f"第{line_no}行: 格式错误，应为4个字段，实际为{len(fields)}个字段"
            )
        name, employee_id, score_text, tenure_text = fields

        if len(employee_id) < 2 or not employee_id[:2].isdigit() or not employee_id.isalnum():
            raise ImportFailure(f"第{line_no}行: 工号格式错误（前两位应为数字部门代码）")

        try:
            score = int(score_text)
        except ValueError:
            raise ImportFailure(f"第{line_no}行: 参与积分必须为整数")
        if score < 0:
            raise ImportFailure(f"第{line_no}行: 参与积分不能为负数")

        try:
            tenure = int(tenure_text)
        except ValueError:
            raise ImportFailure(f"第{line_no}行: 司龄必须为整数（月）")
        if tenure < 0:
            raise ImportFailure(f"第{line_no}行: 司龄不能为负数")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def compute_statistics(self):
        total = len(self.employees)
        dept_counts = Counter(self.get_department(e["employee_id"]) for e in self.employees)
        departments = {}
        for dept in sorted(dept_counts):
            count = dept_counts[dept]
            departments[dept] = (count, count / total if total else 0.0)
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": sum(scores) / total if total else 0.0,
        }

    def print_statistics(self):
        stats = self.compute_statistics()
        print(f"\nTotal number of people: {stats['total']}")
        print("Department headcount ratios:")
        rows = [(dept, count, f"{ratio * 100:.2f}%")
                for dept, (count, ratio) in stats["departments"].items()]
        print(format_table(["Department", "Headcount", "Ratio"], rows))
        print(
            "Participation points distribution - "
            f"max: {stats['score_max']}, min: {stats['score_min']}, "
            f"avg: {stats['score_avg']:.2f}\n"
        )

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def get_preview(self, order="asc"):
        """Return up to 10 records sorted by length of employment."""
        reverse = order == "desc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)
        return ordered[:self.PREVIEW_SIZE]

    def print_preview(self, order="asc"):
        records = self.get_preview(order)
        label = "descending" if order == "desc" else "ascending"
        print(f"\nTop {len(records)} records sorted by length of employment ({label}):")
        rows = [(i, e["name"], e["employee_id"], self.get_department(e["employee_id"]),
                 e["score"], e["tenure"]) for i, e in enumerate(records, start=1)]
        print(format_table(["#", "Name", "Employee ID", "Department", "Points", "Tenure (months)"], rows))
        print()

    def query_by_id(self, employee_id):
        """Return the employee record with exactly this ID, or None."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
