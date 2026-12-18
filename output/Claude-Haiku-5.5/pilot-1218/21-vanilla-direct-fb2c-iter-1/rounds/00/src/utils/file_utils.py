"""File reading, writing and naming helpers."""

import datetime
import os
import re

HEADER_KEYWORDS = ("name", "employee", "id", "姓名", "工号", "编号")
FIELD_SEPARATOR = re.compile(r"[,，\t]")


def _is_int(text):
    try:
        int(text)
        return True
    except ValueError:
        return False


class FileUtils:
    """File helpers for employee import and report saving."""

    def read_text(self, path):
        with open(path, "rb") as handle:
            raw = handle.read()
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                return raw.decode("gbk")
            except UnicodeDecodeError as exc:
                raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码保存文件。") from exc

    def read_employee_file(self, path):
        """Parse a CSV/text employee file.

        Each line: name, employee ID, participation points (integer), length of employment in months.
        A header line is skipped automatically. Returns a list of employee dicts.
        Raises ValueError with a Chinese message if the file is missing or malformed.
        """
        if not os.path.isfile(path):
            raise ValueError(f"文件不存在：{path}")

        text = self.read_text(path)
        employees = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip().lstrip("\ufeff")
            if not line:
                continue

            fields = [field.strip() for field in FIELD_SEPARATOR.split(line)]

            if first_data_line:
                first_data_line = False
                lowered = line.lower()
                has_keyword = any(keyword in lowered for keyword in HEADER_KEYWORDS)
                if has_keyword and len(fields) >= 3 and not _is_int(fields[2]):
                    continue

            if len(fields) < 4 or any(field == "" for field in fields[:4]):
                raise ValueError(
                    f"第{line_no}行数据缺失字段或格式不正确："
                    "每行必须包含姓名、员工编号、参与积分、在职月数。"
                )

            name, employee_id, score_text, tenure_text = fields[:4]

            if not re.fullmatch(r"\d{2}\w*", employee_id):
                raise ValueError(
                    f"第{line_no}行员工编号格式不正确：编号前两位必须为数字（部门代码）。"
                )
            if employee_id in seen_ids:
                raise ValueError(f"第{line_no}行员工编号重复：{employee_id}")

            try:
                score = int(score_text)
            except ValueError as exc:
                raise ValueError(f"第{line_no}行参与积分必须为整数。") from exc
            try:
                tenure = int(tenure_text)
            except ValueError as exc:
                raise ValueError(f"第{line_no}行在职月数必须为整数。") from exc

            if score < 0:
                raise ValueError(f"第{line_no}行参与积分不能为负数。")
            if tenure < 0:
                raise ValueError(f"第{line_no}行在职月数不能为负数。")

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
            raise ValueError("文件中没有有效的员工数据。")
        return employees

    def write_text(self, path, content):
        directory = os.path.dirname(path)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def generate_report_filename(self, now=None):
        """Return file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        now = now or datetime.datetime.now()
        return f"LotteryResults_{now:%Y%m%d_%H%M%S}.txt"
