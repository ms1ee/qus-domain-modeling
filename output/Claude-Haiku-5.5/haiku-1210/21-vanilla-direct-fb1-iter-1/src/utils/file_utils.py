"""File helpers: employee list parsing, timestamped report names, and text output."""

import os
import re
from datetime import datetime


class EmployeeFileError(Exception):
    """Raised when an employee list file cannot be imported."""


def get_department(employee_id):
    """Return the department code, i.e. the first 2 characters of the employee ID."""
    return str(employee_id).strip()[:2]


def _parse_int(text):
    """Return the integer value of text, or None if it is not an integer literal."""
    if text is None or not re.fullmatch(r"[+-]?\d+", text):
        return None
    return int(text)


class FileUtils:
    """Provides file reading/parsing and text output utilities."""

    FILE_ENCODINGS = ("utf-8-sig", "gbk")
    DELIMITERS = (",", ";", "\t")
    EXPECTED_FIELDS = 4

    def read_text(self, path):
        """Read a text file, trying several common encodings."""
        if not os.path.isfile(path):
            raise EmployeeFileError(f"文件不存在：{path}")
        for encoding in self.FILE_ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                raise EmployeeFileError(f"无法读取文件：{exc}") from exc
        raise EmployeeFileError("文件编码无法识别，请使用 UTF-8 或 GBK 编码")

    def _split_fields(self, line):
        """Split a line by the first delimiter found; fall back to whitespace."""
        for delimiter in self.DELIMITERS:
            if delimiter in line:
                return [field.strip() for field in line.split(delimiter)]
        return line.split()

    def parse_employee_text(self, text):
        """
        Parse employee records from text.

        Each record must contain: name, employee ID, participation points (integer),
        length of employment in months (integer). A header line is skipped automatically.
        Returns a list of dicts with keys: name, employee_id, score, tenure.
        """
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line)

            if first_record:
                first_record = False
                if (len(fields) >= self.EXPECTED_FIELDS
                        and _parse_int(fields[2]) is None
                        and _parse_int(fields[3]) is None):
                    continue  # header line

            if len(fields) != self.EXPECTED_FIELDS:
                raise EmployeeFileError(
                    f"第{line_no}行格式错误：应包含4个字段（姓名、工号、参与积分、在职月数），"
                    f"实际为{len(fields)}个字段"
                )

            name, employee_id, score_text, tenure_text = fields

            if not name:
                raise EmployeeFileError(f"第{line_no}行缺少姓名字段")
            if not employee_id:
                raise EmployeeFileError(f"第{line_no}行缺少工号字段")
            if not re.fullmatch(r"\d{2}\S*", employee_id):
                raise EmployeeFileError(f"第{line_no}行工号格式错误：工号前两位必须为数字")
            if employee_id in seen_ids:
                raise EmployeeFileError(f"第{line_no}行工号重复：{employee_id}")

            score = _parse_int(score_text)
            if score is None or score < 0:
                raise EmployeeFileError(f"第{line_no}行参与积分必须为非负整数")

            tenure = _parse_int(tenure_text)
            if tenure is None or tenure < 0:
                raise EmployeeFileError(f"第{line_no}行在职月数必须为非负整数")

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeFileError("文件中没有有效的员工记录")
        return employees

    def load_employee_file(self, path):
        """Load and validate an employee list from a CSV/text file."""
        return self.parse_employee_text(self.read_text(path))

    def generate_report_filename(self, now=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        moment = now or datetime.now()
        return moment.strftime("LotteryResults_%Y%m%d_%H%M%S.txt")

    def write_text(self, path, content):
        """Write text content (UTF-8) to path, creating directories if needed. Returns absolute path."""
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute
