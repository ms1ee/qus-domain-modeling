"""File helpers: employee list parsing, result file naming, and text file writing."""

import os
from datetime import datetime


class EmployeeFileFormatError(Exception):
    """Raised when an employee list file is missing fields or has an invalid format."""


class FileUtils:
    """File-related helper operations used across the lottery system."""

    FIELD_DESCRIPTION = "姓名、工号、参与积分（整数）、工龄（月数）"
    HEADER_KEYWORDS = {"name", "姓名", "employee_id", "employeeid", "工号"}

    def read_employee_file(self, path):
        """Read and validate an employee list file (CSV or plain text).

        Each record must contain: name, employee ID, participation points (integer),
        and length of employment in months (integer). Returns a list of dicts with
        keys "name", "employee_id", "score", "tenure".
        Raises EmployeeFileFormatError with a Chinese message on any problem.
        """
        if not path or not os.path.isfile(path):
            raise EmployeeFileFormatError("文件不存在，请检查文件路径。")
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except UnicodeDecodeError:
            raise EmployeeFileFormatError("文件编码错误，请使用 UTF-8 编码保存文件。")
        except OSError as exc:
            raise EmployeeFileFormatError(f"无法读取文件：{exc}")

        employees = []
        seen_ids = set()
        first_record = True
        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)
            if first_record and fields and fields[0].lower() in self.HEADER_KEYWORDS:
                first_record = False
                continue
            first_record = False
            employee = self._parse_record(fields, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeFileFormatError(
                    f"第{line_no}行：工号 {employee['employee_id']} 重复。"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeFileFormatError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        normalized = line.replace("，", ",")
        if "," in normalized:
            parts = normalized.split(",")
        elif "\t" in normalized:
            parts = normalized.split("\t")
        elif ";" in normalized:
            parts = normalized.split(";")
        else:
            parts = normalized.split()
        return [part.strip() for part in parts]

    def _parse_record(self, fields, line_no):
        if len(fields) < 4:
            raise EmployeeFileFormatError(
                f"第{line_no}行：字段缺失（应包含：{self.FIELD_DESCRIPTION}），"
                f"当前仅有 {len(fields)} 个字段。"
            )
        if len(fields) > 4:
            raise EmployeeFileFormatError(
                f"第{line_no}行：字段过多（应仅包含：{self.FIELD_DESCRIPTION}）。"
            )

        name, employee_id, points_text, tenure_text = fields
        if not name or not employee_id or not points_text or not tenure_text:
            raise EmployeeFileFormatError(f"第{line_no}行：存在空字段，请补全信息。")

        if len(employee_id) < 2 or any(ch not in "0123456789" for ch in employee_id[:2]):
            raise EmployeeFileFormatError(
                f"第{line_no}行：工号格式错误，工号前两位必须为数字。"
            )

        try:
            points = int(points_text)
        except ValueError:
            raise EmployeeFileFormatError(f"第{line_no}行：参与积分必须为整数。")
        if points < 0:
            raise EmployeeFileFormatError(f"第{line_no}行：参与积分不能为负数。")

        try:
            tenure = int(tenure_text)
        except ValueError:
            raise EmployeeFileFormatError(f"第{line_no}行：工龄（月数）必须为整数。")
        if tenure < 0:
            raise EmployeeFileFormatError(f"第{line_no}行：工龄（月数）不能为负数。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    def generate_result_filename(self, now=None):
        """Return a result file name in the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        if now is None:
            now = datetime.now()
        return f"LotteryResults_{now:%Y%m%d_%H%M%S}.txt"

    def write_text_file(self, path, content):
        """Write text content to a UTF-8 encoded file."""
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
