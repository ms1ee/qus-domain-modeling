"""File import/export helpers for employee lists and result files."""

import datetime
import os


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


class FileUtils:
    """Reads employee lists and writes result files."""

    HEADER_NAMES = {"name", "姓名"}
    FIELD_COUNT = 4

    def read_employee_file(self, path):
        """Parse a CSV/text employee list.

        Each record: name, employee ID, participation points (int),
        length of employment in months (int). Returns a list of dicts with
        keys name, employee_id, score, tenure. Raises EmployeeImportError
        (Chinese message) on any missing field or malformed content.
        """
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在或路径无效：{path}")

        lines = self._read_lines(path)
        employees = []
        first_record = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_fields(line)

            if first_record:
                first_record = False
                if fields and fields[0].strip().lower() in self.HEADER_NAMES:
                    continue

            if len(fields) != self.FIELD_COUNT:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：应包含姓名、工号、参与积分、在职月数共"
                    f"{self.FIELD_COUNT}个字段，实际为{len(fields)}个。"
                )

            name, employee_id, points_text, tenure_text = fields

            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少姓名字段。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行缺少工号字段。")
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号前两位必须为数字（部门代码）。"
                )
            if not points_text:
                raise EmployeeImportError(f"第{line_no}行缺少参与积分字段。")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行缺少在职月数字段。")

            score = self._parse_int(points_text, line_no, "参与积分")
            tenure = self._parse_int(tenure_text, line_no, "在职月数")
            if score < 0:
                raise EmployeeImportError(f"第{line_no}行参与积分不能为负数。")
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行在职月数不能为负数。")

            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": score,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _read_lines(path):
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.readlines()
            except UnicodeDecodeError:
                continue
        raise EmployeeImportError("文件编码无法识别，请使用UTF-8或GBK编码。")

    @staticmethod
    def _split_fields(line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _parse_int(text, line_no, label):
        try:
            return int(text)
        except ValueError:
            raise EmployeeImportError(f"第{line_no}行{label}必须为整数，当前值为“{text}”。")

    def build_result_file_name(self, now=None):
        moment = now or datetime.datetime.now()
        return moment.strftime("LotteryResults_%Y%m%d_%H%M%S.txt")

    def write_text_file(self, file_name, content, directory="."):
        """Write text content (UTF-8) and return the absolute path."""
        path = os.path.abspath(os.path.join(directory, file_name))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path
