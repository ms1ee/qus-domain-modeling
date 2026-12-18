"""File handling utilities: employee list import and TXT report saving."""

import os
from datetime import datetime


class EmployeeImportError(Exception):
    """Raised when an employee list file is missing or malformed."""


HEADER_NAMES = ("name", "姓名")


class FileUtils:
    """Reads employee lists and writes timestamped result files."""

    def read_employee_file(self, path):
        """Read a CSV/text employee file.

        Each record must contain: name, employee ID, participation points
        (integer), length of employment in months (integer).
        Fields may be separated by commas, tabs, or whitespace.
        An optional header line (name / 姓名) is skipped.

        Returns a list of dicts with keys: name, employee_id, score, tenure.
        Raises EmployeeImportError with a Chinese message on any problem.
        """
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在: {path}")

        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                lines = f.readlines()
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"无法读取文件，请检查编码(需UTF-8)或权限: {exc}")

        employees = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line:
                continue

            parts = self._split_fields(line)

            if first_data_line:
                first_data_line = False
                if parts and parts[0].lower() in HEADER_NAMES:
                    continue

            if len(parts) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行数据缺失字段：应包含姓名、工号、积分、工作年限(月)"
                )
            if len(parts) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段数量超过4个"
                )

            name, employee_id, score_text, tenure_text = parts

            if not name:
                raise EmployeeImportError(f"第{line_no}行格式错误：姓名不能为空")
            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：工号不能为空且长度至少为2位"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行格式错误：工号 {employee_id} 重复")

            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行格式错误：参与积分必须为整数")

            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行格式错误：工作年限必须为整数(月)")
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行格式错误：工作年限不能为负数")

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工数据")

        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [p.strip() for p in parts]

    @staticmethod
    def timestamp_filename(now=None):
        now = now or datetime.now()
        return now.strftime("LotteryResults_%Y%m%d_%H%M%S.txt")

    def save_text(self, content, directory=None):
        """Save text content to a timestamped TXT file. Returns the file path."""
        directory = directory or os.getcwd()
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, self.timestamp_filename())
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return path
