"""Employee list import, summary statistics, preview and query."""

import csv
import os
import re
from collections import Counter
from datetime import datetime


class EmployeeImportError(Exception):
    """Raised when an employee list file cannot be imported (message is in Chinese)."""


HEADER_KEYWORDS = {
    "name", "姓名", "employee_id", "employee id", "employeeid", "工号",
    "points", "participation points", "积分", "参与积分",
    "tenure", "length of employment", "工龄", "在职月数",
}

PREVIEW_SIZE = 10


class EmployeeManager:
    """Holds the imported employee list and provides statistics and queries."""

    def __init__(self):
        self.employees = []
        self.source_file = None
        self.imported_at = None

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import a CSV/text employee list. Returns the number of records loaded.

        Each line must contain: name, employee ID, participation points (int),
        length of employment in months (int). Separators: comma or tab.
        On any error an EmployeeImportError with a Chinese message is raised and
        the currently loaded list is left unchanged.
        """
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在: {path}")
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except UnicodeDecodeError:
            raise EmployeeImportError("文件编码无法识别，请使用 UTF-8 编码")
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件: {exc}")

        records = self.parse_lines(lines)
        self.employees = records
        self.source_file = path
        self.imported_at = datetime.now()
        return len(records)

    def parse_lines(self, lines):
        """Parse raw text lines into employee dicts. Raises EmployeeImportError on error."""
        records = []
        seen_ids = set()
        header_checked = False

        for line_no, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            delimiter = "\t" if "\t" in line else ","
            try:
                fields = next(csv.reader([line], delimiter=delimiter))
            except (csv.Error, StopIteration):
                raise EmployeeImportError(f"第{line_no}行: 格式不正确，无法解析")
            fields = [field.strip() for field in fields]

            if not header_checked:
                header_checked = True
                if any(field.lower() in HEADER_KEYWORDS for field in fields):
                    continue  # optional header row

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行: 字段缺失，应包含 姓名、工号、参与积分、工龄(月)，共4个字段"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行: 字段数量过多，应仅包含 姓名、工号、参与积分、工龄(月)"
                )

            name, employee_id, points_text, tenure_text = fields
            if not name or not employee_id or not points_text or not tenure_text:
                raise EmployeeImportError(f"第{line_no}行: 字段缺失，所有字段均不能为空")

            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{line_no}行: 工号格式不正确（前两位必须为数字，用于标识部门）"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行: 工号 {employee_id} 重复")
            seen_ids.add(employee_id)

            score = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄(月)")

            records.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not records:
            raise EmployeeImportError("名单中没有有效记录")
        return records

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_name):
        if not re.fullmatch(r"\d+", text):
            raise EmployeeImportError(f"第{line_no}行: {field_name} 必须为非负整数，当前值为 '{text}'")
        return int(text)

    # ----------------------------------------------------------------- summary
    @staticmethod
    def department_of(employee):
        """Department code = first 2 digits of the employee ID."""
        return employee["employee_id"][:2]

    def department_ratios(self):
        """Return list of (department code, headcount, ratio in percent), sorted by code."""
        total = len(self.employees)
        counts = Counter(self.department_of(e) for e in self.employees)
        rows = []
        for code in sorted(counts):
            ratio = counts[code] / total * 100 if total else 0.0
            rows.append((code, counts[code], ratio))
        return rows

    def points_statistics(self):
        """Return (max, min, average) of participation points."""
        if not self.employees:
            return 0, 0, 0.0
        scores = [e["score"] for e in self.employees]
        return max(scores), min(scores), sum(scores) / len(scores)

    def summary_lines(self):
        lines = [
            "=== Employee List Summary ===",
            f"Source file: {self.source_file}",
            f"Total number of employees: {len(self.employees)}",
            "Department headcount ratios (department = first 2 digits of employee ID):",
        ]
        for code, count, ratio in self.department_ratios():
            lines.append(f"  Department {code}: {count} ({ratio:.2f}%)")
        max_p, min_p, avg_p = self.points_statistics()
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {max_p}")
        lines.append(f"  Minimum: {min_p}")
        lines.append(f"  Average: {avg_p:.2f}")
        return lines

    def print_summary(self):
        if not self.employees:
            print("No employee data available.")
            return
        print("\n".join(self.summary_lines()))

    # ----------------------------------------------------------- preview/query
    def preview(self, order="asc"):
        """Top 10 records sorted by length of employment. order: 'asc' or 'desc'."""
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ordered[:PREVIEW_SIZE]

    def print_preview(self, order="asc"):
        if not self.employees:
            print("No employee data available.")
            return
        label = "ascending" if order == "asc" else "descending"
        print(f"Top {PREVIEW_SIZE} employees by length of employment ({label}):")
        for index, record in enumerate(self.preview(order), 1):
            print(
                f"  {index:>2}. {record['name']} | ID: {record['employee_id']} | "
                f"Points: {record['score']} | Tenure: {record['tenure']} months"
            )

    def find_by_id(self, employee_id):
        """Precise lookup by employee ID. Returns the employee dict or None."""
        for record in self.employees:
            if record["employee_id"] == employee_id:
                return record
        return None
