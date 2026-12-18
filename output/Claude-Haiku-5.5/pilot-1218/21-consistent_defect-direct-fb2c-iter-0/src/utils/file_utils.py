"""File handling helpers: employee list import and TXT report saving."""

import datetime
import os


def extract_department(employee_id):
    """Return the department code, i.e. the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class FileUtils:
    """Reads employee lists and writes text files."""

    HEADER_NAMES = ("name", "姓名")
    ENCODINGS = ("utf-8-sig", "gbk")

    def read_employee_file(self, path):
        """Read an employee CSV/text file.

        Each record must contain: name, employee ID, participation points
        (integer) and length of employment in months (integer).

        Returns a list of dicts with keys: name, employee_id, score, tenure.
        Raises FileNotFoundError or ValueError (with a Chinese message) on error.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")

        text = self._read_text(path)
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines:
            raise ValueError("文件为空，导入终止。")

        records = []
        for line_no, line in enumerate(lines, start=1):
            fields = self._split_line(line)

            if line_no == 1 and fields and fields[0].strip().lower() in self.HEADER_NAMES:
                continue

            if len(fields) < 4:
                raise ValueError(
                    f"第{line_no}行格式错误：字段缺失（需要：姓名、工号、参与积分、在职月数）。导入终止。"
                )

            name, employee_id, score_text, tenure_text = (f.strip() for f in fields[:4])

            if not name or not employee_id or not score_text or not tenure_text:
                raise ValueError(
                    f"第{line_no}行格式错误：存在空字段（需要：姓名、工号、参与积分、在职月数）。导入终止。"
                )

            try:
                score = int(score_text)
            except ValueError:
                raise ValueError(f"第{line_no}行格式错误：参与积分必须为整数（当前值：{score_text}）。导入终止。")

            try:
                tenure = int(tenure_text)
            except ValueError:
                raise ValueError(f"第{line_no}行格式错误：在职月数必须为整数（当前值：{tenure_text}）。导入终止。")

            if tenure < 0:
                raise ValueError(f"第{line_no}行格式错误：在职月数不能为负数。导入终止。")

            records.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": score,
                    "tenure": tenure,
                }
            )

        if not records:
            raise ValueError("文件中没有有效的员工记录，导入终止。")
        return records

    def save_text_file(self, path, content):
        """Write text content to the given path (UTF-8) and return the path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def build_report_filename(self, now=None):
        """Return a file name formatted as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        if now is None:
            now = datetime.datetime.now()
        return now.strftime("LotteryResults_%Y%m%d_%H%M%S.txt")

    def build_report_path(self, directory=None, now=None):
        """Return the full path for a new report file."""
        if directory is None:
            directory = os.getcwd()
        return os.path.join(directory, self.build_report_filename(now))

    def _read_text(self, path):
        last_error = None
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read()
            except UnicodeDecodeError as exc:
                last_error = exc
        raise ValueError(f"文件编码无法识别，请使用 UTF-8 或 GBK 编码：{last_error}")

    @staticmethod
    def _split_line(line):
        if "," in line:
            return line.split(",")
        if "\t" in line:
            return line.split("\t")
        return line.split()
