"""File utilities: employee list import (CSV/TXT) and TXT result saving."""

import os
from datetime import datetime


class EmployeeFileError(Exception):
    """Raised when the employee list file is missing or malformed (message in Chinese)."""


class FileUtils:
    """Reads employee lists and writes result files."""

    FIELD_COUNT = 4
    HEADER_KEYWORDS = {
        "name", "姓名", "id", "employee_id", "工号", "员工编号",
        "score", "points", "积分", "tenure", "工龄", "months", "月",
    }

    # ------------------------------------------------------------------
    # Employee list import
    # ------------------------------------------------------------------
    def read_employee_file(self, path: str) -> list:
        """Parse a CSV/text file with fields: name, employee ID, points, tenure(months).

        Returns a list of dicts with keys: name, employee_id, score, tenure.
        Raises EmployeeFileError (Chinese message) on any problem.
        """
        path = (path or "").strip().strip('"').strip("'")
        if not path:
            raise EmployeeFileError("未提供文件路径。")
        if not os.path.isfile(path):
            raise EmployeeFileError(f"文件不存在：{path}")

        text = self._read_text(path)

        employees = []
        seen_ids = set()
        data_rows = 0
        for lineno, raw in enumerate(text.splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_line(line)
            if data_rows == 0 and self._is_header(fields):
                continue
            data_rows += 1
            record = self._parse_record(fields, lineno)
            if record["employee_id"] in seen_ids:
                raise EmployeeFileError(f"第 {lineno} 行：工号 {record['employee_id']} 重复。")
            seen_ids.add(record["employee_id"])
            employees.append(record)

        if not employees:
            raise EmployeeFileError("文件中没有有效的员工记录。")
        return employees

    def _read_text(self, path: str) -> str:
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as f:
                    return f.read()
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                raise EmployeeFileError(f"无法读取文件：{exc}") from exc
        raise EmployeeFileError("文件编码无法识别，请使用 UTF-8 或 GBK 编码。")

    @staticmethod
    def _split_line(line: str) -> list:
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        elif ";" in line:
            parts = line.split(";")
        else:
            parts = line.split()
        return [p.strip() for p in parts]

    def _is_header(self, fields: list) -> bool:
        if len(fields) < 3:
            return False
        if self._is_int(fields[2]):
            return False
        lowered = {f.lower() for f in fields}
        return bool(lowered & {k.lower() for k in self.HEADER_KEYWORDS})

    @staticmethod
    def _is_int(value: str) -> bool:
        try:
            int(value)
            return True
        except (TypeError, ValueError):
            return False

    def _parse_record(self, fields: list, lineno: int) -> dict:
        if len(fields) < self.FIELD_COUNT:
            raise EmployeeFileError(
                f"第 {lineno} 行：缺少必填字段（需要：姓名、工号、积分、工龄），"
                f"实际字段数为 {len(fields)}。"
            )
        if len(fields) > self.FIELD_COUNT:
            raise EmployeeFileError(
                f"第 {lineno} 行：格式错误，字段数量超过 {self.FIELD_COUNT} 个。"
            )

        name, employee_id, points_raw, tenure_raw = fields

        if not name:
            raise EmployeeFileError(f"第 {lineno} 行：缺少姓名字段。")
        if not employee_id:
            raise EmployeeFileError(f"第 {lineno} 行：缺少工号字段。")
        if len(employee_id) < 2 or not employee_id[:2].isdigit():
            raise EmployeeFileError(
                f"第 {lineno} 行：格式错误，工号前两位必须为数字（用于部门划分）。"
            )
        if not points_raw:
            raise EmployeeFileError(f"第 {lineno} 行：缺少参与积分字段。")
        if not self._is_int(points_raw):
            raise EmployeeFileError(f"第 {lineno} 行：格式错误，参与积分必须为整数。")
        if not tenure_raw:
            raise EmployeeFileError(f"第 {lineno} 行：缺少工龄字段。")
        if not self._is_int(tenure_raw):
            raise EmployeeFileError(f"第 {lineno} 行：格式错误，工龄（月）必须为整数。")

        points = int(points_raw)
        tenure = int(tenure_raw)
        if points < 0:
            raise EmployeeFileError(f"第 {lineno} 行：参与积分不能为负数。")
        if tenure < 0:
            raise EmployeeFileError(f"第 {lineno} 行：工龄（月）不能为负数。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    # ------------------------------------------------------------------
    # Result saving
    # ------------------------------------------------------------------
    @staticmethod
    def build_filename(now=None) -> str:
        now = now or datetime.now()
        return now.strftime("LotteryResults_%Y%m%d_%H%M%S.txt")

    def save_text(self, content: str, directory=None) -> str:
        """Write content to LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        directory = directory or os.getcwd()
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, self.build_filename())
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        return path
