"""File reading and writing helpers for the lottery system."""

import csv
import os
from datetime import datetime


class FileUtils:
    """Handles employee list import and TXT report output."""

    REQUIRED_FIELD_COUNT = 4
    HEADER_KEYWORDS = {
        "name", "姓名", "employee_id", "employee id", "employeeid", "id", "工号",
        "score", "points", "积分", "participation points",
        "tenure", "工龄", "months", "月数", "length of employment",
    }

    def read_employee_file(self, path):
        """Parse a CSV/text employee list.

        Each record must contain: name, employee ID, participation points (integer),
        length of employment in months (integer).

        Returns a list of dicts with keys: name, employee_id, score, tenure.
        Raises ValueError with a Chinese message when the file is invalid.
        """
        if not path or not os.path.isfile(path):
            raise ValueError(f"文件不存在：{path}，导入已终止。")

        content = self._read_text(path)
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw in enumerate(content.splitlines(), start=1):
            if not raw.strip():
                continue

            fields = self._split_line(raw)

            if first_record:
                first_record = False
                if any(f.strip().lower() in self.HEADER_KEYWORDS for f in fields):
                    continue  # header line

            if len(fields) < self.REQUIRED_FIELD_COUNT or any(
                f == "" for f in fields[: self.REQUIRED_FIELD_COUNT]
            ):
                raise ValueError(
                    f"第{line_no}行格式错误：字段缺失（需包含姓名、工号、参与积分、工龄四个字段）。导入已终止。"
                )

            name, employee_id, score_text, tenure_text = fields[: self.REQUIRED_FIELD_COUNT]

            if len(employee_id) < 2:
                raise ValueError(f"第{line_no}行格式错误：工号长度不足。导入已终止。")

            try:
                score = int(score_text)
            except ValueError:
                raise ValueError(
                    f"第{line_no}行格式错误：参与积分必须为整数（当前值：{score_text}）。导入已终止。"
                ) from None

            try:
                tenure = int(tenure_text)
            except ValueError:
                raise ValueError(
                    f"第{line_no}行格式错误：工龄（月）必须为整数（当前值：{tenure_text}）。导入已终止。"
                ) from None

            if tenure < 0:
                raise ValueError(f"第{line_no}行格式错误：工龄不能为负数。导入已终止。")

            if employee_id in seen_ids:
                raise ValueError(f"第{line_no}行错误：工号重复（{employee_id}）。导入已终止。")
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
            raise ValueError("名单为空，导入已终止。")

        return employees

    def _read_text(self, path):
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                return f.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as f:
                return f.read()

    @staticmethod
    def _split_line(raw):
        if "," in raw:
            row = next(csv.reader([raw]))
            return [field.strip() for field in row]
        if "\t" in raw:
            return [field.strip() for field in raw.split("\t")]
        return [field.strip() for field in raw.split()]

    @staticmethod
    def make_report_filename(now=None):
        """Return file name in the format LotteryResults_YYYYMMDD_HHMMSS.txt."""
        now = now or datetime.now()
        return f"LotteryResults_{now:%Y%m%d_%H%M%S}.txt"

    def save_text(self, content, directory=None, now=None):
        """Save content to a timestamped TXT file and return its path."""
        directory = directory or os.getcwd()
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, self.make_report_filename(now))
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return path
