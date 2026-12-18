"""File reading and writing helpers."""

import os
from datetime import datetime


class EmployeeImportError(ValueError):
    """Raised when an employee file cannot be imported."""


class FileUtils:
    """Handles employee list import and timestamped TXT export."""

    HEADER_KEYWORDS = {
        "name", "姓名",
        "employee_id", "employee id", "employeeid", "id", "工号", "员工编号", "编号",
        "points", "积分", "参与积分",
        "tenure", "工龄", "工龄（月）", "工龄(月)", "length_of_employment",
    }

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or os.path.join(os.getcwd(), "output")

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def read_employee_file(self, file_path):
        """Read and validate an employee CSV/text file.

        Each record must contain: name, employee ID, participation points (int),
        length of employment in months (int). Returns a list of dicts with keys
        "name", "employee_id", "score", "tenure".
        """
        if not file_path or not os.path.isfile(file_path):
            raise EmployeeImportError(f"文件不存在：{file_path}")

        text = self._read_text(file_path)
        records = []
        seen_ids = set()
        first_content_line = True

        for line_no, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip().lstrip("\ufeff").replace("，", ",")
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line)

            if first_content_line:
                first_content_line = False
                if self._is_header(fields):
                    continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：每行应包含姓名、员工编号、参与积分、工龄（月）共4个字段，"
                    f"实际为{len(fields)}个字段。导入已终止。"
                )

            name, employee_id, points_text, tenure_text = fields

            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少必填字段：姓名。导入已终止。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行缺少必填字段：员工编号。导入已终止。")
            if not points_text:
                raise EmployeeImportError(f"第{line_no}行缺少必填字段：参与积分。导入已终止。")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行缺少必填字段：工龄（月）。导入已终止。")

            if len(employee_id) < 2 or not (employee_id[0].isdigit() and employee_id[1].isdigit()):
                raise EmployeeImportError(
                    f"第{line_no}行员工编号格式错误：前两位必须为数字（用于部门划分）。导入已终止。"
                )

            try:
                points = int(points_text)
            except ValueError:
                raise EmployeeImportError(
                    f"第{line_no}行参与积分必须为整数：{points_text}。导入已终止。"
                ) from None

            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(
                    f"第{line_no}行工龄（月）必须为整数：{tenure_text}。导入已终止。"
                ) from None

            if points < 0:
                raise EmployeeImportError(f"第{line_no}行参与积分不能为负数。导入已终止。")
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行工龄（月）不能为负数。导入已终止。")

            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行员工编号重复：{employee_id}。导入已终止。")
            seen_ids.add(employee_id)

            records.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录。导入已终止。")
        return records

    def _read_text(self, file_path):
        try:
            with open(file_path, "r", encoding="utf-8-sig") as handle:
                return handle.read()
        except UnicodeDecodeError:
            with open(file_path, "r", encoding="gbk") as handle:
                return handle.read()

    @staticmethod
    def _split_fields(line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _is_header(self, fields):
        lowered = [field.lower() for field in fields]
        return any(field in self.HEADER_KEYWORDS for field in lowered)

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #
    def build_timestamped_name(self, prefix, extension="txt", timestamp=None):
        stamp = (timestamp or datetime.now()).strftime("%Y%m%d_%H%M%S")
        return f"{prefix}_{stamp}.{extension}"

    def write_timestamped_file(self, prefix, content, extension="txt"):
        """Write content to output_dir/<prefix>_<timestamp>.<extension>; returns the absolute path."""
        os.makedirs(self.output_dir, exist_ok=True)
        file_name = self.build_timestamped_name(prefix, extension)
        path = os.path.join(self.output_dir, file_name)
        counter = 1
        while os.path.exists(path):
            stem = file_name.rsplit(".", 1)[0]
            path = os.path.join(self.output_dir, f"{stem}_{counter}.{extension}")
            counter += 1
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)
