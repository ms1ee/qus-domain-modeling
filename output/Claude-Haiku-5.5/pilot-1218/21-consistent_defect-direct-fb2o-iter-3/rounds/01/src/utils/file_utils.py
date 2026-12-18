"""File helpers: employee list import, text writing and report file naming."""

import csv
import os
from datetime import datetime

HEADER_KEYWORDS = {"name", "姓名"}


def get_department(employee_id: str) -> str:
    """Return the department code, i.e. the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class FileUtils:
    """Provides file-related operations used across the system."""

    def read_employees(self, path: str) -> list:
        """Read an employee CSV/text file.

        Each valid line must contain: name, employee ID, participation points
        (integer), and length of employment in months (integer).
        Fields may be separated by commas or tabs. An optional header line
        whose first field is "name" or "姓名" is skipped.

        Returns a list of dicts with keys: name, employee_id, score, tenure.
        Raises ValueError (with Chinese message) on any format problem.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在: {path}")

        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                lines = f.read().splitlines()
        except UnicodeDecodeError:
            raise ValueError("文件编码错误，请使用 UTF-8 编码")

        employees = []
        seen_ids = set()
        for line_no, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line:
                continue
            delimiter = "\t" if "\t" in line else ","
            fields = [f.strip() for f in next(csv.reader([line], delimiter=delimiter))]

            if line_no == 1 and fields and fields[0].lower() in HEADER_KEYWORDS:
                continue

            if len(fields) < 4:
                raise ValueError(
                    f"第{line_no}行缺少字段: 需要 姓名,工号,参与积分,入职月数 共4个字段，"
                    f"实际 {len(fields)} 个"
                )
            if len(fields) > 4:
                raise ValueError(
                    f"第{line_no}行格式错误: 需要 4 个字段，实际 {len(fields)} 个"
                )

            name, employee_id, score_text, tenure_text = fields

            if not name:
                raise ValueError(f"第{line_no}行缺少姓名")
            if not employee_id:
                raise ValueError(f"第{line_no}行缺少工号")
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise ValueError(f"第{line_no}行工号格式错误: 工号前两位必须为数字")
            if employee_id in seen_ids:
                raise ValueError(f"第{line_no}行工号重复: {employee_id}")

            if not score_text:
                raise ValueError(f"第{line_no}行缺少参与积分")
            try:
                score = int(score_text)
            except ValueError:
                raise ValueError(f"第{line_no}行参与积分必须为整数: {score_text}")

            if not tenure_text:
                raise ValueError(f"第{line_no}行缺少入职月数")
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise ValueError(f"第{line_no}行入职月数必须为整数: {tenure_text}")
            if tenure < 0:
                raise ValueError(f"第{line_no}行入职月数不能为负数")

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

    def ensure_dir(self, directory: str) -> None:
        """Create a directory (and parents) if it does not exist."""
        if directory:
            os.makedirs(directory, exist_ok=True)

    def write_text(self, path: str, content: str) -> str:
        """Write text content to a UTF-8 file, creating parent folders. Returns absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        self.ensure_dir(directory)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return os.path.abspath(path)

    @staticmethod
    def timestamp_filename(now: datetime = None) -> str:
        """Return a file name of the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        if now is None:
            now = datetime.now()
        return f"LotteryResults_{now.strftime('%Y%m%d_%H%M%S')}.txt"
