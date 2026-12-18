import os
import re
from datetime import datetime


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported. The message is in Chinese."""


class FileUtils:
    """File reading, parsing and writing helpers."""

    HEADER_NAMES = {"name", "姓名"}
    OUTPUT_DIR = "output"
    SPLIT_PATTERN = re.compile(r"[,\t，]")

    def read_employee_file(self, path):
        """Read and parse an employee CSV/text file.

        Returns a list of dicts with keys: name, employee_id, score, tenure.
        Raises EmployeeImportError with a Chinese message on any failure.
        """
        path = (path or "").strip().strip('"').strip("'")
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在: {path}")
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except UnicodeDecodeError:
            raise EmployeeImportError("文件编码错误，请使用UTF-8编码保存")
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件: {exc}")
        return self.parse_employee_lines(lines)

    def parse_employee_lines(self, lines):
        """Parse raw lines of an employee list into employee dicts."""
        employees = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue

            fields = [field.strip() for field in self.SPLIT_PATTERN.split(line)]

            if first_data_line:
                first_data_line = False
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    # Optional header line such as "name,employee_id,points,tenure"
                    continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：应包含姓名、员工编号、参与积分、入职月数四个字段，"
                    f"当前为{len(fields)}个字段"
                )

            name, employee_id, points_text, tenure_text = fields

            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少姓名字段")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行缺少员工编号字段")
            if not points_text:
                raise EmployeeImportError(f"第{line_no}行缺少参与积分字段")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行缺少入职月数字段")

            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{line_no}行员工编号格式错误：员工编号前两位必须为数字（用于识别部门）"
                )

            try:
                points = int(points_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行参与积分必须为整数")
            if points < 0:
                raise EmployeeImportError(f"第{line_no}行参与积分不能为负数")

            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行入职月数必须为整数")
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行入职月数不能为负数")

            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行员工编号重复: {employee_id}")
            seen_ids.add(employee_id)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("员工名单为空，未读取到任何有效记录")
        return employees

    def default_output_path(self, prefix="lottery_results", extension="txt"):
        """Build a timestamped output path: output/lottery_results_YYYYMMDD_HHMMSS.txt."""
        os.makedirs(self.OUTPUT_DIR, exist_ok=True)
        filename = f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}.{extension}"
        return os.path.abspath(os.path.join(self.OUTPUT_DIR, filename))

    def write_text(self, path, content):
        """Write text content (UTF-8) to path. Returns the absolute path."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    @staticmethod
    def now_string():
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
