"""File helpers: employee list import and TXT report output."""

import os
import re
from datetime import datetime


class FileUtils:
    """Reads employee lists from CSV/text files and writes TXT result files."""

    ENCODINGS = ("utf-8-sig", "gbk", "utf-8")
    FIELD_SEPARATOR = re.compile(r"[,\t\uff0c]")  # comma, tab, full-width comma
    HEADER_FIRST_FIELDS = ("name", "\u59d3\u540d")  # "name", "姓名"
    REQUIRED_FIELDS = 4

    def read_employee_file(self, path):
        """Parse an employee file.

        Each record must contain: name, employee ID, participation points
        (integer) and length of employment in months (integer).
        Raises ValueError with a Chinese message when the import fails.
        """
        if not path or not os.path.isfile(path):
            raise ValueError("导入失败：文件不存在或路径无效。")

        lines = self._read_lines(path)
        employees = []
        seen_ids = set()

        start = 1 if lines and self._is_header(lines[0]) else 0
        for line_no, raw in enumerate(lines[start:], start=start + 1):
            if not raw.strip():
                continue
            employee = self.parse_employee_line(raw, line_no)
            if employee["employee_id"] in seen_ids:
                raise ValueError(
                    f"导入失败：第{line_no}行员工编号 {employee['employee_id']} 重复。"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise ValueError("导入失败：文件中没有有效的员工记录。")
        return employees

    def parse_employee_line(self, raw, line_no):
        """Parse one record line into an employee dict."""
        text = raw.strip()
        fields = [part.strip() for part in self.FIELD_SEPARATOR.split(text)]
        if len(fields) == 1:
            fields = text.split()

        if len(fields) < self.REQUIRED_FIELDS or any(
            f == "" for f in fields[: self.REQUIRED_FIELDS]
        ):
            raise ValueError(
                f"导入失败：第{line_no}行缺少字段（需要：姓名、员工编号、参与积分、工作年限）。"
            )
        if len(fields) > self.REQUIRED_FIELDS:
            raise ValueError(f"导入失败：第{line_no}行格式不正确，字段数量超过4个。")

        name, employee_id, score_text, tenure_text = fields

        if len(employee_id) < 2:
            raise ValueError(
                f"导入失败：第{line_no}行员工编号 '{employee_id}' 无效（至少需要2位）。"
            )

        try:
            score = int(score_text)
        except ValueError:
            raise ValueError(f"导入失败：第{line_no}行参与积分必须为整数。")
        if score < 0:
            raise ValueError(f"导入失败：第{line_no}行参与积分不能为负数。")

        try:
            tenure = int(tenure_text)
        except ValueError:
            raise ValueError(f"导入失败：第{line_no}行工作年限必须为整数（月）。")
        if tenure < 0:
            raise ValueError(f"导入失败：第{line_no}行工作年限不能为负数。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    def save_text(self, content, filename, directory=None):
        """Write text content to a UTF-8 file and return its absolute path."""
        target_dir = directory or os.getcwd()
        os.makedirs(target_dir, exist_ok=True)
        path = os.path.abspath(os.path.join(target_dir, filename))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    @staticmethod
    def make_result_filename(now=None):
        """Return a file name in the form LotteryResults_YYYYMMDD_HHMMSS.txt."""
        moment = now or datetime.now()
        return f"LotteryResults_{moment.strftime('%Y%m%d_%H%M%S')}.txt"

    def _read_lines(self, path):
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                raise ValueError(f"导入失败：无法读取文件（{exc}）。")
        raise ValueError("导入失败：无法识别文件编码，请使用 UTF-8 或 GBK 编码。")

    def _is_header(self, line):
        first = line.split(",")[0].strip().lower()
        first = first.replace("\ufeff", "")
        return first in self.HEADER_FIRST_FIELDS
