"""File handling and employee data utilities."""

import os
import re
import statistics
from datetime import datetime

LABELS = ("姓名", "工号", "参与积分", "工龄（月）")
FIELD_SPLIT_PATTERN = re.compile(r"[,\t;，]")
HEADER_NAME_VALUES = {"name", "姓名"}
HEADER_SCORE_VALUES = {"points", "score", "参与积分", "积分"}
ENCODINGS = ("utf-8-sig", "gbk")


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported. The message is in Chinese."""


class FileUtils:
    """Reads employee lists, computes summaries and saves text files."""

    # ----- Import -----

    def read_text_file(self, path):
        """Read a text file and return its lines, trying several encodings."""
        if not path or not os.path.isfile(path):
            raise EmployeeImportError("文件不存在或路径无效，导入已终止。")
        for encoding in ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                raise EmployeeImportError("无法读取文件（{}），导入已终止。".format(exc))
        raise EmployeeImportError("文件编码无法识别（请使用 UTF-8 或 GBK 编码），导入已终止。")

    def load_employees(self, path):
        """Import an employee list from a CSV/text file."""
        lines = self.read_text_file(path)
        return self.parse_employee_lines(lines)

    def parse_employee_lines(self, lines):
        """Parse raw lines into employee dictionaries, validating every field."""
        rows = [(number, line.strip()) for number, line in enumerate(lines, start=1) if line.strip()]
        if not rows:
            raise EmployeeImportError("文件内容为空，导入已终止。")

        start = 0
        first_fields = self._split(rows[0][1])
        if (len(first_fields) == 4
                and first_fields[0].lower() in HEADER_NAME_VALUES
                and first_fields[2].lower() in HEADER_SCORE_VALUES):
            start = 1

        employees = []
        seen_ids = set()
        for line_number, text in rows[start:]:
            fields = self._split(text)
            if len(fields) != 4:
                raise EmployeeImportError(
                    "第{}行格式错误：每行必须包含姓名、工号、参与积分、工龄（月）4个字段，导入已终止。".format(line_number))

            missing = [label for label, value in zip(LABELS, fields) if not value]
            if missing:
                raise EmployeeImportError(
                    "第{}行缺少字段：{}，导入已终止。".format(line_number, "、".join(missing)))

            name, employee_id, score_text, tenure_text = fields

            if len(employee_id) < 2:
                raise EmployeeImportError(
                    "第{}行工号长度不足（至少需要2位用于识别部门），导入已终止。".format(line_number))

            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeImportError(
                    "第{}行参与积分必须为整数，导入已终止。".format(line_number))

            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(
                    "第{}行工龄（月）必须为整数，导入已终止。".format(line_number))
            if tenure < 0:
                raise EmployeeImportError(
                    "第{}行工龄（月）不能为负数，导入已终止。".format(line_number))

            if employee_id in seen_ids:
                raise EmployeeImportError(
                    "第{}行工号重复（{}），导入已终止。".format(line_number, employee_id))
            seen_ids.add(employee_id)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })
        return employees

    @staticmethod
    def _split(text):
        return [field.strip() for field in FIELD_SPLIT_PATTERN.split(text)]

    # ----- Analysis helpers -----

    @staticmethod
    def department_of(employee_id):
        """Department code is parsed from the first 2 digits of the employee ID."""
        return str(employee_id)[:2]

    def summarize(self, employees):
        """Return summary statistics for the employee list."""
        total = len(employees)
        counts = {}
        for employee in employees:
            dept = self.department_of(employee["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1

        departments = {}
        for dept in sorted(counts):
            departments[dept] = {
                "count": counts[dept],
                "ratio": counts[dept] / total if total else 0.0,
            }

        scores = [employee["score"] for employee in employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else None,
            "score_min": min(scores) if scores else None,
            "score_avg": statistics.fmean(scores) if scores else None,
        }

    def sort_by_tenure(self, employees, descending=False):
        """Return a new list sorted by length of employment."""
        return sorted(employees, key=lambda employee: employee["tenure"], reverse=descending)

    def find_by_id(self, employees, employee_id):
        """Return the employee with the given ID, or None."""
        target = str(employee_id).strip()
        for employee in employees:
            if employee["employee_id"] == target:
                return employee
        return None

    # ----- Output -----

    def save_text_with_timestamp(self, content, directory="."):
        """Save content to LotteryResults_YYYYMMDD_HHMMSS.txt and return its absolute path."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(directory, "LotteryResults_{}.txt".format(timestamp))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)
