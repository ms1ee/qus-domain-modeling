"""File handling utilities: employee list parsing and TXT output."""

import os
import re
from datetime import datetime


class EmployeeImportError(Exception):
    """Raised when an employee list file cannot be imported."""


class FileUtils:
    """Provides file reading, parsing and writing helpers."""

    ENCODINGS = ("utf-8-sig", "gbk", "utf-8")
    DELIMITER_PATTERN = re.compile(r"[,\t;\uff0c\uff1b]")
    HEADER_NAMES = {"name", "\u59d3\u540d"}
    FIELD_COUNT = 4

    def read_text_file(self, path):
        """Read a text file and return its lines."""
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise EmployeeImportError("文件编码无法识别，请使用 UTF-8 或 GBK 编码。")

    def parse_employee_file(self, path):
        """
        Parse an employee list file.
        Each record: name, employee ID, participation points (int), length of employment in months (int).
        Returns a list of employee dicts with keys: name, employee_id, score, tenure.
        Raises EmployeeImportError with a Chinese message on any format problem.
        """
        lines = self.read_text_file(path)
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue

            fields = self._split_fields(text)

            if first_record:
                first_record = False
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue

            if len(fields) != self.FIELD_COUNT or any(field == "" for field in fields):
                raise EmployeeImportError(
                    f"第 {line_no} 行格式错误：每条记录必须包含姓名、工号、参与积分、在职月数四个字段，且不能缺失。"
                )

            name, employee_id, points_text, tenure_text = fields

            if not re.fullmatch(r"\d{2,}", employee_id):
                raise EmployeeImportError(
                    f"第 {line_no} 行工号格式错误：工号必须为数字且前两位用于识别部门。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第 {line_no} 行工号重复：{employee_id}。")

            score = self._parse_non_negative_int(points_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)

            seen_ids.add(employee_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": score,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise EmployeeImportError("文件中未包含任何有效的员工记录。")
        return employees

    def _split_fields(self, text):
        if self.DELIMITER_PATTERN.search(text):
            parts = self.DELIMITER_PATTERN.split(text)
        else:
            parts = text.split()
        return [part.strip() for part in parts]

    def _parse_non_negative_int(self, text, label, line_no):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(f"第 {line_no} 行{label}格式错误：必须为整数。")
        if value < 0:
            raise EmployeeImportError(f"第 {line_no} 行{label}格式错误：不能为负数。")
        return value

    def make_result_filename(self, when=None):
        """Return a file name in the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        when = when or datetime.now()
        return when.strftime("LotteryResults_%Y%m%d_%H%M%S.txt")

    def write_text_file(self, path, content):
        """Write text content (UTF-8) to path and return its absolute path."""
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)
