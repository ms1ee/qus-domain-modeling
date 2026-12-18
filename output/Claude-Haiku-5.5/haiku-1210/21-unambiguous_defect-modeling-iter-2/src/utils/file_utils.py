"""File handling utilities: employee list import and text file export."""

import os
from datetime import datetime

DEFAULT_OUTPUT_DIR = "lottery_results"


class EmployeeImportError(ValueError):
    """Raised when an employee list file cannot be imported."""


def _is_int(text: str) -> bool:
    try:
        int(text)
        return True
    except (TypeError, ValueError):
        return False


class FileUtils:
    """Reads employee list files and writes timestamped TXT result files."""

    ENCODINGS = ("utf-8-sig", "gb18030")

    def __init__(self, output_dir: str = DEFAULT_OUTPUT_DIR):
        self.output_dir = output_dir

    # ------------------------------------------------------------------ #
    # Employee list import
    # ------------------------------------------------------------------ #
    def load_employee_file(self, path: str) -> list:
        """Parse a CSV/text employee list.

        Each record must contain: name, employee ID, participation points
        (integer), length of employment in months (integer).
        Returns a list of dicts with keys: name, employee_id, score, tenure.
        Raises EmployeeImportError (message in Chinese) on any problem.
        """
        if not path or not os.path.isfile(path):
            raise EmployeeImportError("导入失败：文件不存在或路径无效。导入已终止。")

        text = self._read_text(path)

        records = []
        seen_ids = set()
        first_line = True

        for line_no, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue

            fields = self._split_fields(line)

            if first_line:
                first_line = False
                # Optional header line such as "name,employee_id,points,tenure"
                if len(fields) == 4 and not _is_int(fields[2]) and not _is_int(fields[3]):
                    continue

            if len(fields) != 4:
                raise self._error(
                    line_no,
                    f"字段数量应为4（姓名、员工编号、参与积分、工龄月数），实际为{len(fields)}个",
                )

            name, employee_id, points_text, tenure_text = fields

            if not name:
                raise self._error(line_no, "姓名字段缺失")
            if not employee_id:
                raise self._error(line_no, "员工编号字段缺失")
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise self._error(line_no, "员工编号格式不正确（前两位应为数字部门代码）")
            if employee_id in seen_ids:
                raise self._error(line_no, f"员工编号重复：{employee_id}")
            if not points_text:
                raise self._error(line_no, "参与积分字段缺失")
            if not _is_int(points_text):
                raise self._error(line_no, "参与积分必须为整数")
            if not tenure_text:
                raise self._error(line_no, "工龄月数字段缺失")
            if not _is_int(tenure_text):
                raise self._error(line_no, "工龄月数必须为整数")

            points = int(points_text)
            tenure = int(tenure_text)
            if points < 0 or tenure < 0:
                raise self._error(line_no, "参与积分和工龄月数不能为负数")

            seen_ids.add(employee_id)
            records.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": points,
                    "tenure": tenure,
                }
            )

        if not records:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。导入已终止。")

        return records

    @staticmethod
    def _error(line_no: int, reason: str) -> EmployeeImportError:
        return EmployeeImportError(f"导入失败（第{line_no}行）：{reason}。导入已终止。")

    @staticmethod
    def _split_fields(line: str) -> list:
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        elif ";" in line:
            parts = line.split(";")
        else:
            parts = line.split()
        return [p.strip() for p in parts]

    def _read_text(self, path: str) -> str:
        with open(path, "rb") as f:
            data = f.read()
        for encoding in self.ENCODINGS:
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise EmployeeImportError("导入失败：无法识别文件编码，请使用UTF-8或GB18030编码。导入已终止。")

    # ------------------------------------------------------------------ #
    # Output
    # ------------------------------------------------------------------ #
    @staticmethod
    def timestamp(now=None) -> str:
        now = now or datetime.now()
        return now.strftime("%Y%m%d_%H%M%S")

    def write_text_file(self, content: str, prefix: str) -> str:
        """Write content to a timestamped TXT file and return its absolute path."""
        os.makedirs(self.output_dir, exist_ok=True)
        stamp = self.timestamp()
        path = os.path.join(self.output_dir, f"{prefix}_{stamp}.txt")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.output_dir, f"{prefix}_{stamp}_{counter}.txt")
            counter += 1
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return os.path.abspath(path)
