"""File helpers: employee list parsing and timestamped TXT output."""

import os
from datetime import datetime


class EmployeeFileError(Exception):
    """Raised when an employee list file cannot be imported."""


class FileUtils:
    """Reads employee list files and writes timestamped TXT result files."""

    ENCODINGS = ("utf-8-sig", "gbk")
    HEADER_NAMES = ("name", "姓名")
    DELIMITERS = (",", "\t", ";", "，", "；")
    FIELD_COUNT = 4

    def read_employee_file(self, path):
        """Parse an employee CSV/text file.

        Each record: name, employee ID, participation points (int),
        length of employment in months (int). Returns a list of dicts with
        keys "name", "employee_id", "score", "tenure".
        Raises EmployeeFileError (Chinese message) on any format problem.
        """
        if not os.path.isfile(path):
            raise EmployeeFileError(f"文件不存在：{path}")
        lines = self.read_text_lines(path)
        records = []
        seen_ids = set()
        first_data_line = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)
            if first_data_line:
                first_data_line = False
                if fields and fields[0].strip().lower() in self.HEADER_NAMES:
                    continue
            record = self._parse_record(fields, line_no)
            if record["employee_id"] in seen_ids:
                raise EmployeeFileError(
                    f"第 {line_no} 行：员工编号 {record['employee_id']} 重复。")
            seen_ids.add(record["employee_id"])
            records.append(record)
        if not records:
            raise EmployeeFileError("文件中没有有效的员工记录。")
        return records

    def read_text_lines(self, path):
        """Read a text file trying several common encodings."""
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError as exc:
                last_error = exc
            except OSError as exc:
                raise EmployeeFileError(f"无法读取文件：{exc}") from exc
        raise EmployeeFileError(f"文件编码无法识别（请使用 UTF-8 或 GBK）：{last_error}")

    def write_timestamped_text(self, content, directory, prefix):
        """Write content to <directory>/<prefix>_<timestamp>.txt and return the path."""
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(directory, f"{prefix}_{stamp}.txt")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(directory, f"{prefix}_{stamp}_{counter}.txt")
            counter += 1
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def _split_fields(self, line):
        for delimiter in self.DELIMITERS:
            if delimiter in line:
                return [field.strip() for field in line.split(delimiter)]
        return line.split()

    def _parse_record(self, fields, line_no):
        if len(fields) < self.FIELD_COUNT:
            raise EmployeeFileError(
                f"第 {line_no} 行：字段缺失（需要 姓名、员工编号、参与积分、工龄 四个字段，"
                f"实际 {len(fields)} 个）。")
        if len(fields) > self.FIELD_COUNT:
            raise EmployeeFileError(
                f"第 {line_no} 行：字段数量过多（应为 {self.FIELD_COUNT} 个，实际 {len(fields)} 个）。")
        name, employee_id, points_text, tenure_text = fields
        if not name:
            raise EmployeeFileError(f"第 {line_no} 行：姓名字段缺失。")
        if not employee_id:
            raise EmployeeFileError(f"第 {line_no} 行：员工编号字段缺失。")
        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeFileError(
                f"第 {line_no} 行：员工编号格式错误（前两位须为数字部门编码）。")
        points = self._parse_int(points_text, "参与积分", line_no)
        tenure = self._parse_int(tenure_text, "工龄（月）", line_no)
        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_int(text, label, line_no):
        if not text:
            raise EmployeeFileError(f"第 {line_no} 行：{label}字段缺失。")
        try:
            value = int(text)
        except ValueError:
            raise EmployeeFileError(
                f"第 {line_no} 行：{label}必须为整数，实际为 '{text}'。") from None
        if value < 0:
            raise EmployeeFileError(f"第 {line_no} 行：{label}不能为负数。")
        return value
