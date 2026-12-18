"""File handling utilities: reading employee lists and writing TXT output."""

import datetime
import os


class EmployeeFormatError(Exception):
    """Raised when the employee list is missing fields or malformed."""


def _parse_non_negative_int(value, field_label, line_no):
    try:
        number = int(value)
    except ValueError:
        raise EmployeeFormatError(
            f"第{line_no}行格式错误：{field_label}必须为整数，实际值为 '{value}'。"
        )
    if number < 0:
        raise EmployeeFormatError(
            f"第{line_no}行格式错误：{field_label}必须为非负整数，实际值为 {number}。"
        )
    return number


class FileUtils:
    """Provides file reading, employee list parsing and timestamped TXT saving."""

    ENCODINGS = ("utf-8-sig", "gbk")
    HEADER_WORDS = ("name", "姓名")

    def __init__(self, output_dir=None):
        if output_dir is None:
            root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
            output_dir = os.path.join(root, "output")
        self.output_dir = output_dir

    def read_lines(self, path):
        """Read a text file trying several common encodings."""
        for encoding in self.ENCODINGS:
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise EmployeeFormatError("文件编码无法识别，请使用 UTF-8 或 GBK 编码。")

    def parse_employee_file(self, path):
        """
        Parse an employee list file.
        Each record: name, employee_id, participation points (int), tenure in months (int),
        separated by comma, tab or whitespace. Lines starting with '#' are comments.
        An optional header line (name/姓名 in the first field) is skipped.
        Returns a list of employee dicts.
        """
        if not os.path.isfile(path):
            raise EmployeeFormatError(f"文件不存在：{path}")

        lines = self.read_lines(path)
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            if "," in line:
                fields = line.split(",")
            elif "\t" in line:
                fields = line.split("\t")
            else:
                fields = line.split()
            fields = [field.strip() for field in fields]

            if first_record:
                first_record = False
                if fields and fields[0].lower() in self.HEADER_WORDS:
                    continue

            if len(fields) < 4:
                raise EmployeeFormatError(
                    f"第{line_no}行缺少字段：需要 姓名、工号、参与积分、工龄 四个字段，"
                    f"实际只有 {len(fields)} 个。"
                )
            if len(fields) > 4:
                raise EmployeeFormatError(
                    f"第{line_no}行格式错误：应只包含 4 个字段，实际有 {len(fields)} 个。"
                )

            name, employee_id, score_text, tenure_text = fields
            if not name or not employee_id or not score_text or not tenure_text:
                raise EmployeeFormatError(f"第{line_no}行缺少字段：存在空白字段。")
            if len(employee_id) < 2:
                raise EmployeeFormatError(f"第{line_no}行格式错误：工号长度不足 2 位。")
            if employee_id in seen_ids:
                raise EmployeeFormatError(f"第{line_no}行错误：工号 {employee_id} 重复。")

            score = _parse_non_negative_int(score_text, "参与积分", line_no)
            tenure = _parse_non_negative_int(tenure_text, "工龄(月)", line_no)

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
                "department": employee_id[:2],
            })

        if not employees:
            raise EmployeeFormatError("文件中没有有效的员工记录。")
        return employees

    def save_text_file(self, prefix, content):
        """
        Save text content into output_dir as '<prefix>_YYYYMMDD_HHMMSS.txt'.
        If a file with that name already exists (same second), a numeric suffix
        '_1', '_2', ... is appended so that no earlier result is overwritten.
        Returns the path of the written file.
        """
        os.makedirs(self.output_dir, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = f"{prefix}_{timestamp}"
        path = os.path.join(self.output_dir, base_name + ".txt")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.output_dir, f"{base_name}_{counter}.txt")
            counter += 1
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path
