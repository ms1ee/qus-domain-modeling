"""File handling utilities: reading employee lists and writing reports."""

import datetime
import os
import re


class FileUtils:
    """Provides file reading, parsing and writing helpers."""

    FIELD_SPLIT_PATTERN = re.compile(r"[,\t;，；]")
    REQUIRED_FIELDS = 4
    ENCODINGS = ("utf-8-sig", "gbk")
    HEADER_NAME_TOKENS = {"name", "姓名"}
    HEADER_SCORE_TOKENS = {"score", "points", "积分", "参与积分"}

    def __init__(self):
        pass

    def read_text(self, path: str) -> str:
        """Read a text file trying UTF-8 first, then GBK."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError:
                continue
        raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码")

    def write_text(self, path: str, content: str) -> str:
        """Write text content (UTF-8) to path and return the absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def generate_report_filename(self, now: datetime.datetime | None = None) -> str:
        """Return file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        current = now if now is not None else datetime.datetime.now()
        return f"LotteryResults_{current:%Y%m%d_%H%M%S}.txt"

    def parse_employee_file(self, path: str) -> list:
        """Parse a CSV/text employee list.

        Each record must contain: name, employee ID, participation points
        (integer), length of employment in months (non-negative integer).
        Raises ValueError with a Chinese message on any format problem.
        """
        text = self.read_text(path)
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            fields = [part.strip() for part in self.FIELD_SPLIT_PATTERN.split(line)]

            if first_record:
                first_record = False
                if self._is_header(fields):
                    continue

            if len(fields) < self.REQUIRED_FIELDS:
                raise ValueError(
                    f"第{line_no}行格式错误：字段缺失（应包含姓名、工号、参与积分、工龄共4个字段）"
                )
            if len(fields) > self.REQUIRED_FIELDS:
                raise ValueError(
                    f"第{line_no}行格式错误：字段数量超出（应包含姓名、工号、参与积分、工龄共4个字段）"
                )

            name, employee_id, score_text, tenure_text = fields

            if not name:
                raise ValueError(f"第{line_no}行格式错误：姓名字段缺失")
            if not employee_id:
                raise ValueError(f"第{line_no}行格式错误：工号字段缺失")
            if len(employee_id) < 2:
                raise ValueError(f"第{line_no}行格式错误：工号长度不足，无法解析部门")
            if not score_text:
                raise ValueError(f"第{line_no}行格式错误：参与积分字段缺失")
            if not tenure_text:
                raise ValueError(f"第{line_no}行格式错误：工龄字段缺失")

            try:
                score = int(score_text)
            except ValueError:
                raise ValueError(f"第{line_no}行格式错误：参与积分必须为整数") from None

            try:
                tenure = int(tenure_text)
            except ValueError:
                raise ValueError(f"第{line_no}行格式错误：工龄必须为整数（月）") from None
            if tenure < 0:
                raise ValueError(f"第{line_no}行格式错误：工龄必须为非负整数（月）")

            if employee_id in seen_ids:
                raise ValueError(f"第{line_no}行数据错误：工号 {employee_id} 重复")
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
            raise ValueError("文件中没有有效的员工记录")
        return employees

    def _is_header(self, fields: list) -> bool:
        first = fields[0].lower() if fields else ""
        second = fields[2].lower() if len(fields) > 2 else ""
        return first in self.HEADER_NAME_TOKENS or second in self.HEADER_SCORE_TOKENS
