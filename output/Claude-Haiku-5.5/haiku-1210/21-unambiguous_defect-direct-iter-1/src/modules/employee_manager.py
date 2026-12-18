"""Employee list import, statistics, preview and query."""

import csv
import os
import re
from collections import Counter


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported (message is in Chinese)."""


_ID_PATTERN = re.compile(r"^\d{2}[A-Za-z0-9_\-]*$")
_HEADER_KEYWORDS = {
    "name", "employee_id", "employeeid", "employee id", "id", "score",
    "points", "tenure", "months", "姓名", "工号", "员工编号", "积分", "工龄",
}
_FIELD_LABELS = ["姓名", "工号", "参与积分", "工龄"]


class EmployeeManager:
    """Manages the employee list: import, statistics, preview and query."""

    def __init__(self):
        self.employees = []

    # ------------------------------------------------------------------ import
    def load_file(self, file_path):
        """Import employees from a CSV/text file. Replaces the list only on success."""
        records = self.parse_file(file_path)
        self.employees = records
        return records

    def parse_file(self, file_path):
        """Parse the file and return a list of employee dicts. Raises EmployeeImportError."""
        if not file_path or not os.path.isfile(file_path):
            raise EmployeeImportError(f"文件不存在：{file_path}")

        lines = self._read_lines(file_path)
        records = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            is_csv = "," in line and "\t" not in line
            fields = self._split_fields(line)

            if first_data_line:
                first_data_line = False
                if self._is_header(fields):
                    continue

            record = self._build_record(fields, line_no, is_csv)
            if record["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行：工号 '{record['employee_id']}' 重复。"
                )
            seen_ids.add(record["employee_id"])
            records.append(record)

        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return records

    @staticmethod
    def _read_lines(file_path):
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(file_path, "r", encoding=encoding) as handle:
                    return handle.readlines()
            except UnicodeDecodeError:
                continue
        raise EmployeeImportError("无法识别文件编码（请使用 UTF-8 或 GBK）。")

    @staticmethod
    def _split_fields(line):
        if "\t" in line:
            parts = line.split("\t")
        elif "," in line:
            parts = next(csv.reader([line]))
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _is_header(fields):
        if not fields:
            return False
        lowered = {field.lower() for field in fields}
        has_keyword = any(field in _HEADER_KEYWORDS for field in lowered)
        last_is_int = EmployeeManager._is_int(fields[-1])
        return has_keyword and not last_is_int

    @staticmethod
    def _is_int(value):
        try:
            int(value)
            return True
        except (TypeError, ValueError):
            return False

    def _build_record(self, fields, line_no, is_csv):
        if not is_csv and len(fields) > 4:
            # Whitespace-separated: names may contain spaces.
            name = " ".join(fields[:-3]).strip()
            employee_id, score, tenure = fields[-3], fields[-2], fields[-1]
            fields = [name, employee_id, score, tenure]
        if len(fields) < 4:
            raise EmployeeImportError(
                f"第{line_no}行：字段缺失（需要4个字段：姓名、工号、参与积分、工龄），"
                f"实际检测到 {len(fields)} 个字段。"
            )
        if len(fields) > 4:
            raise EmployeeImportError(
                f"第{line_no}行：字段数量过多（需要4个字段：姓名、工号、参与积分、工龄）。"
            )

        for label, value in zip(_FIELD_LABELS, fields):
            if not value:
                raise EmployeeImportError(f"第{line_no}行：字段缺失：{label}。")

        name, employee_id, score_text, tenure_text = fields

        if not _ID_PATTERN.match(employee_id):
            raise EmployeeImportError(
                f"第{line_no}行：工号格式不正确（前两位必须为数字）：'{employee_id}'。"
            )

        try:
            score = int(score_text)
        except ValueError:
            raise EmployeeImportError(
                f"第{line_no}行：参与积分必须为整数，实际为 '{score_text}'。"
            )
        if score < 0:
            raise EmployeeImportError(f"第{line_no}行：参与积分不能为负数。")

        try:
            tenure = int(tenure_text)
        except ValueError:
            raise EmployeeImportError(
                f"第{line_no}行：工龄（月数）必须为整数，实际为 '{tenure_text}'。"
            )
        if tenure < 0:
            raise EmployeeImportError(f"第{line_no}行：工龄不能为负数。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
            "department": employee_id[:2],
        }

    # -------------------------------------------------------------- statistics
    def compute_statistics(self):
        """Return summary statistics as a dict."""
        employees = self.employees
        total = len(employees)
        counts = Counter(e["department"] for e in employees)
        scores = [e["score"] for e in employees]
        return {
            "total": total,
            "department_counts": dict(counts),
            "department_ratios": {d: c / total for d, c in counts.items()} if total else {},
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / total) if total else 0.0,
        }

    def print_summary(self):
        """Print the employee list summary."""
        if not self.employees:
            print("No employee data loaded.")
            return
        stats = self.compute_statistics()
        total = stats["total"]
        print("=" * 60)
        print("Employee List Summary")
        print("=" * 60)
        print(f"Total number of people: {total}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for dept in sorted(stats["department_counts"]):
            count = stats["department_counts"][dept]
            ratio = stats["department_ratios"][dept] * 100
            print(f"  Department {dept}: {count} ({ratio:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    # ----------------------------------------------------------- preview/query
    def preview(self, descending=False, limit=10):
        """Return up to `limit` records sorted by length of employment."""
        ordered = sorted(
            self.employees,
            key=lambda e: (e["tenure"], e["name"]),
            reverse=descending,
        )
        return ordered[:limit]

    def print_preview(self, descending=False, limit=10):
        """Print the top records sorted by length of employment."""
        if not self.employees:
            print("No employee data loaded.")
            return
        order = "descending" if descending else "ascending"
        rows = self.preview(descending=descending, limit=limit)
        print(f"Top {len(rows)} employees by length of employment ({order}):")
        self._print_table(rows)

    def query_by_id(self, employee_id):
        """Return the employee with the given ID, or None."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None

    @staticmethod
    def _print_table(rows):
        print(f"{'No.':<5}{'Name':<20}{'Employee ID':<16}{'Dept':<6}{'Points':<10}{'Tenure(m)':<10}")
        print("-" * 67)
        for index, emp in enumerate(rows, start=1):
            print(
                f"{index:<5}{emp['name']:<20}{emp['employee_id']:<16}"
                f"{emp['department']:<6}{emp['score']:<10}{emp['tenure']:<10}"
            )
