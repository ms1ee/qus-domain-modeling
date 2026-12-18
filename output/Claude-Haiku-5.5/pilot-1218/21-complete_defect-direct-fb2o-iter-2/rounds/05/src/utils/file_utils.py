"""File reading and writing helpers for the lottery system."""

import os
from datetime import datetime


class FileUtils:
    """Reads employee lists from CSV/text files and writes TXT output files."""

    DEFAULT_OUTPUT_DIR = "output"
    HEADER_KEYWORDS = ("name", "employee", "score", "tenure", "姓名", "工号", "积分", "工龄")

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or self.DEFAULT_OUTPUT_DIR

    # ------------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------------
    def read_employee_file(self, path):
        """Parse an employee list file.

        Each data line must contain: name, employee ID, participation points
        (non-negative integer) and length of employment in months (non-negative
        integer). Fields may be separated by commas (ASCII or full-width) or tabs,
        or by whitespace. Lines starting with '#' and empty lines are ignored.
        An optional header line is skipped automatically.

        Returns a list of dicts with keys: name, employee_id, score, tenure.
        Raises ValueError (with a Chinese message) on any format problem.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except UnicodeDecodeError as exc:
            raise ValueError("文件编码错误，请使用 UTF-8 编码保存名单文件") from exc

        employees = []
        seen_ids = set()
        seen_data = False

        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip().replace("，", ",")
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line)

            if not seen_data and self._is_header(fields):
                continue
            seen_data = True

            if len(fields) != 4:
                raise ValueError(
                    f"第{lineno}行格式错误：每行必须包含姓名、工号、参与积分、工龄四个字段"
                )

            name, employee_id, score_text, tenure_text = fields

            if not name:
                raise ValueError(f"第{lineno}行缺少姓名字段")
            if not employee_id:
                raise ValueError(f"第{lineno}行缺少工号字段")
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise ValueError(f"第{lineno}行工号格式错误：工号前两位必须为数字")
            if employee_id in seen_ids:
                raise ValueError(f"第{lineno}行工号重复：{employee_id}")

            score = self._parse_non_negative_int(score_text, lineno, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, lineno, "工龄（月）")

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
            raise ValueError("名单为空，未导入任何员工")
        return employees

    def _split_fields(self, line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _is_header(self, fields):
        if len(fields) < 3:
            return False
        joined = " ".join(fields).lower()
        has_keyword = any(keyword in joined for keyword in self.HEADER_KEYWORDS)
        return has_keyword and not self._is_int(fields[2])

    @staticmethod
    def _is_int(text):
        try:
            int(text)
            return True
        except ValueError:
            return False

    @staticmethod
    def _parse_non_negative_int(text, lineno, label):
        try:
            value = int(text)
        except ValueError:
            raise ValueError(f"第{lineno}行{label}必须为整数")
        if value < 0:
            raise ValueError(f"第{lineno}行{label}不能为负数")
        return value

    # ------------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------------
    def make_timestamp_path(self, prefix, extension="txt"):
        """Build a timestamped file path inside the output directory."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{prefix}_{stamp}.{extension}")

    def write_text_file(self, path, content):
        """Write text content (UTF-8) to path, creating directories as needed.

        Returns the absolute path of the written file.
        """
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)
