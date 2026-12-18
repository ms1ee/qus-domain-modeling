"""Employee list import, statistics, preview and query."""

import csv
import os
from datetime import datetime

from modules.statistics_utils import dept_code
from utils.file_utils import FileUtils
from utils.table_utils import format_table


class EmployeeImportError(Exception):
    """Raised when an employee file cannot be imported. The message is in Chinese."""


class EmployeeList:
    """Holds the imported employee records as dicts.

    Each record has keys: name, employee_id, score (participation points), tenure (months).
    """

    HEADER_KEYWORDS = {"name", "姓名", "employee_id", "employeeid", "工号", "员工编号", "id"}
    PREVIEW_LIMIT = 10

    def __init__(self):
        self.source_file = None
        self.imported_at = None
        self.employees = []
        self.file_utils = FileUtils()

    @property
    def total_count(self):
        return len(self.employees)

    def import_file(self, path):
        """Import a CSV/text file. Raises EmployeeImportError (Chinese message) on failure."""
        try:
            lines = self.file_utils.read_text_lines(path)
        except (OSError, ValueError):
            raise EmployeeImportError(f"文件不存在或无法读取：{path}，导入终止。")
        records = self.parse_lines(lines)
        self.employees = records
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return records

    def parse_lines(self, lines):
        """Parse raw text lines into employee records, validating every field."""
        records = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            if not raw.strip():
                continue
            fields = self._split_line(raw, line_no)

            if first_data_line:
                first_data_line = False
                if fields and fields[0].strip().lower() in self.HEADER_KEYWORDS:
                    continue

            if len(fields) < 4:
                if any(field == "" for field in fields) or len(fields) == 0:
                    raise EmployeeImportError(
                        f"第{line_no}行缺少字段，必须包含姓名、工号、参与积分、工龄（月）四个字段，导入终止。")
                raise EmployeeImportError(
                    f"第{line_no}行格式错误，必须包含姓名、工号、参与积分、工龄（月）四个字段，导入终止。")
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误，字段数量超过四个，导入终止。")

            name, employee_id, points_text, tenure_text = fields
            if not name or not employee_id or not points_text or not tenure_text:
                raise EmployeeImportError(f"第{line_no}行缺少字段，导入终止。")

            if len(employee_id) < 2 or not (employee_id[0].isdigit() and employee_id[1].isdigit()):
                raise EmployeeImportError(f"第{line_no}行工号格式错误（前两位须为数字），导入终止。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{employee_id}，导入终止。")

            try:
                points = int(points_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行参与积分必须为整数，导入终止。")
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行工龄（月）必须为整数，导入终止。")
            if points < 0 or tenure < 0:
                raise EmployeeImportError(f"第{line_no}行参与积分或工龄不能为负数，导入终止。")

            seen_ids.add(employee_id)
            records.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not records:
            raise EmployeeImportError("未找到有效员工记录，导入终止。")
        return records

    def _split_line(self, raw, line_no):
        text = raw.replace("，", ",")
        if "\t" in text:
            delimiter = "\t"
        elif ";" in text:
            delimiter = ";"
        else:
            delimiter = ","
        try:
            row = next(csv.reader([text], delimiter=delimiter))
        except (csv.Error, StopIteration):
            raise EmployeeImportError(f"第{line_no}行格式错误，导入终止。")
        return [item.strip() for item in row]

    def get_statistics(self):
        """Return total count, department headcount ratios and points distribution."""
        total = len(self.employees)
        headcount = {}
        for employee in self.employees:
            code = dept_code(employee["employee_id"])
            headcount[code] = headcount.get(code, 0) + 1

        departments = {
            code: {"headcount": count, "ratio": count / total if total else 0.0}
            for code, count in sorted(headcount.items())
        }
        scores = [employee["score"] for employee in self.employees]
        return {
            "total": total,
            "departments": departments,
            "points_max": max(scores) if scores else 0,
            "points_min": min(scores) if scores else 0,
            "points_avg": round(sum(scores) / total, 2) if total else 0.0,
        }

    def print_summary(self):
        stats = self.get_statistics()
        print("\n--- Employee List Summary ---")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        rows = [[code, info["headcount"], f"{info['ratio'] * 100:.2f}%"]
                for code, info in stats["departments"].items()]
        print(format_table(["Department", "Headcount", "Ratio"], rows))
        print("Participation points distribution:")
        print(f"  Maximum: {stats['points_max']}")
        print(f"  Minimum: {stats['points_min']}")
        print(f"  Average: {stats['points_avg']}")

    def preview(self, descending=True):
        """Return up to 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:self.PREVIEW_LIMIT]

    def print_preview(self, descending=True):
        records = self.preview(descending)
        order = "descending" if descending else "ascending"
        print(f"\n--- Preview: top {len(records)} records by length of employment ({order}) ---")
        rows = [[i, e["name"], e["employee_id"], e["score"], e["tenure"]]
                for i, e in enumerate(records, start=1)]
        print(format_table(["No.", "Name", "Employee ID", "Points", "Tenure (months)"], rows))

    def find_by_id(self, employee_id):
        """Return the employee dict with the given ID, or None."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
