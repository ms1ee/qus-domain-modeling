"""File reading and writing helpers for the lottery system."""

import os
from datetime import datetime


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


class FileUtils:
    """Handles employee list parsing and text file output."""

    HEADER_NAMES = ("name", "姓名")
    REPORT_DIR = "reports"

    def read_employee_file(self, path):
        """Read and validate an employee list (CSV/TXT).

        Each record must contain: name, employee ID, participation points
        (integer) and length of employment in months (integer).
        Returns a list of employee dicts with keys:
        name, employee_id, score, tenure.
        Raises EmployeeImportError on any missing field or format error.
        """
        path = path.strip().strip('"').strip("'")
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}，导入已终止。")
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except UnicodeDecodeError:
            raise EmployeeImportError("文件编码不正确，请使用UTF-8编码保存后重新导入，导入已终止。")
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}，导入已终止。")

        employees = []
        seen_ids = set()
        header_checked = False
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_line(line)
            if not header_checked:
                header_checked = True
                if fields and fields[0].strip().lower() in self.HEADER_NAMES:
                    continue
            employees.append(self._parse_record(fields, line_no, seen_ids))

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")
        return employees

    @staticmethod
    def _split_line(line):
        """Split a line by comma, semicolon, tab, or whitespace."""
        normalized = line.replace("，", ",").replace("；", ";")
        for separator in (",", ";", "\t"):
            if separator in normalized:
                fields = [part.strip() for part in normalized.split(separator)]
                break
        else:
            fields = normalized.split()
        # Drop trailing empty fields produced by a trailing separator.
        while len(fields) > 4 and fields[-1] == "":
            fields.pop()
        return fields

    def _parse_record(self, fields, line_no, seen_ids):
        if len(fields) < 4:
            raise EmployeeImportError(
                f"第{line_no}行缺少字段（应包含：姓名、工号、参与积分、在职月数），导入已终止。"
            )
        if len(fields) > 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误（字段数量应为4个），导入已终止。"
            )

        name, employee_id, points_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"第{line_no}行缺少字段：姓名，导入已终止。")
        if not employee_id:
            raise EmployeeImportError(f"第{line_no}行缺少字段：工号，导入已终止。")
        if not points_text:
            raise EmployeeImportError(f"第{line_no}行缺少字段：参与积分，导入已终止。")
        if not tenure_text:
            raise EmployeeImportError(f"第{line_no}行缺少字段：在职月数，导入已终止。")
        if len(employee_id) < 2:
            raise EmployeeImportError(
                f"第{line_no}行工号格式错误（长度不足，无法解析部门），导入已终止。"
            )
        if employee_id in seen_ids:
            raise EmployeeImportError(f"第{line_no}行工号重复：{employee_id}，导入已终止。")

        score = self._parse_non_negative_int(points_text, line_no, "参与积分")
        tenure = self._parse_non_negative_int(tenure_text, line_no, "在职月数")
        seen_ids.add(employee_id)
        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_name):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(
                f"第{line_no}行字段「{field_name}」必须为整数（当前值：{text}），导入已终止。"
            )
        if value < 0:
            raise EmployeeImportError(
                f"第{line_no}行字段「{field_name}」不能为负数（当前值：{text}），导入已终止。"
            )
        return value

    def write_text_file(self, path, content):
        """Write text content to a file (UTF-8). Returns the absolute path."""
        absolute = os.path.abspath(path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_timestamped_path(self, prefix, directory=None):
        """Build a timestamped TXT file path inside the report directory."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        directory = directory or self.REPORT_DIR
        return os.path.join(directory, f"{prefix}_{stamp}.txt")
