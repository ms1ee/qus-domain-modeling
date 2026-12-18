"""File import/export helpers for the lottery system."""

import os
import time
from datetime import datetime


class EmployeeImportError(ValueError):
    """Raised when an employee list cannot be imported. Message is in Chinese."""


class FileUtils:
    """Reads employee lists and writes timestamped TXT output files."""

    DEFAULT_OUTPUT_DIR = "."
    REQUIRED_FIELDS = ("姓名", "工号", "积分", "工龄")
    HEADER_NAMES = {"name", "姓名"}
    TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"

    def read_employees(self, path):
        """Parse a CSV/text employee file.

        Each record: name, employee ID, participation points (integer),
        length of employment in months (integer).
        Returns a list of dicts with keys: name, employee_id, score, tenure.
        Raises EmployeeImportError with a Chinese message on any problem.
        """
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")

        lines = self._read_lines(path)
        employees = []
        seen_ids = set()
        first_content = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue

            parts = self._split(line)

            if first_content:
                first_content = False
                if parts and parts[0].lower() in self.HEADER_NAMES:
                    continue  # header row

            if len(parts) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：需要包含姓名、工号、积分、工龄四个字段，"
                    f"实际为{len(parts)}个字段"
                )

            missing = [label for label, value in zip(self.REQUIRED_FIELDS, parts) if not value]
            if missing:
                raise EmployeeImportError(f"第{line_no}行缺少字段：{'、'.join(missing)}")

            name, emp_id, score_text, tenure_text = parts

            if not emp_id.isdigit() or len(emp_id) < 2:
                raise EmployeeImportError(f"第{line_no}行工号格式错误：工号应为至少两位数字")

            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{emp_id}")

            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行积分格式错误：积分必须为整数")

            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行工龄格式错误：工龄必须为整数（月）")

            if score < 0:
                raise EmployeeImportError(f"第{line_no}行积分错误：积分不能为负数")
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行工龄错误：工龄不能为负数")

            seen_ids.add(emp_id)
            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录")

        return employees

    def save_text(self, content, prefix, directory=None, timestamp=None):
        """Write content to {directory}/{prefix}_YYYYMMDD_HHMMSS.txt.

        The file is written to the current working directory by default.
        timestamp: optional datetime used for the file name (defaults to now).
        If a file with the same name already exists, the function waits briefly
        for the next second (a bounded number of times) before overwriting.
        Returns the absolute path of the file.
        """
        directory = self.DEFAULT_OUTPUT_DIR if directory is None else directory
        if directory not in ("", "."):
            os.makedirs(directory, exist_ok=True)

        moment = timestamp or datetime.now()
        path = os.path.join(directory, f"{prefix}_{moment.strftime(self.TIMESTAMP_FORMAT)}.txt")
        attempts = 0
        while os.path.exists(path) and attempts < 2:
            time.sleep(1.0)
            attempts += 1
            moment = timestamp or datetime.now()
            path = os.path.join(directory, f"{prefix}_{moment.strftime(self.TIMESTAMP_FORMAT)}.txt")

        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    @staticmethod
    def _read_lines(path):
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise EmployeeImportError("文件编码无法识别，请使用 UTF-8 或 GBK 编码保存")

    @staticmethod
    def _split(line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        elif ";" in line:
            parts = line.split(";")
        else:
            parts = line.split()
        return [part.strip() for part in parts]
