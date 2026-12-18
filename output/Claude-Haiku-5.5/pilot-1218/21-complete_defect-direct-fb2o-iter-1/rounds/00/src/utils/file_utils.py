"""File reading, parsing and writing helpers."""

import os
from datetime import datetime


class FileUtils:
    """Handles employee list parsing and TXT output."""

    DEFAULT_OUTPUT_DIR = "output"
    HEADER_NAMES = {"姓名", "name"}

    def __init__(self, output_dir=None):
        self.output_dir = output_dir or self.DEFAULT_OUTPUT_DIR

    def read_text_lines(self, path: str) -> list:
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                return f.readlines()
        except FileNotFoundError:
            raise ValueError(f"文件不存在: {path}")
        except (OSError, UnicodeDecodeError) as exc:
            raise ValueError(f"无法读取文件: {exc}")

    @staticmethod
    def _split(line: str) -> list:
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [p.strip() for p in parts]

    @staticmethod
    def _parse_non_negative_int(text: str, line_no: int, field: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise ValueError(f"第{line_no}行{field}格式错误：必须为整数，实际为 '{text}'")
        if value < 0:
            raise ValueError(f"第{line_no}行{field}格式错误：不能为负数，实际为 {value}")
        return value

    def load_employees(self, path: str) -> list:
        """Parse an employee CSV/text file.

        Each record: name, employee_id, participation points (integer),
        length of employment in months (integer). An optional header line is skipped.
        Raises ValueError with a Chinese message on any format problem.
        """
        lines = self.read_text_lines(path)
        employees = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line:
                continue
            parts = self._split(line)

            if first_data_line:
                first_data_line = False
                if parts[0].lower() in self.HEADER_NAMES:
                    continue

            if len(parts) < 4 or any(not p for p in parts[:4]):
                raise ValueError(
                    f"第{line_no}行缺少必要字段（需包含姓名、工号、参与积分、工龄月数）"
                )
            if len(parts) > 4:
                raise ValueError(
                    f"第{line_no}行格式错误：应包含4个字段，实际为{len(parts)}个字段"
                )

            name, employee_id, score_text, tenure_text = parts
            if len(employee_id) < 2:
                raise ValueError(f"第{line_no}行工号格式错误：工号至少需要2位（前两位为部门代码）")
            if employee_id in seen_ids:
                raise ValueError(f"第{line_no}行工号重复：{employee_id}")

            score = self._parse_non_negative_int(score_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄月数")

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
            raise ValueError("名单为空，未导入任何员工记录")
        return employees

    def write_text(self, filename: str, content: str) -> str:
        """Write content to output_dir/filename and return the absolute path."""
        os.makedirs(self.output_dir, exist_ok=True)
        path = os.path.abspath(os.path.join(self.output_dir, filename))
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return path

    @staticmethod
    def timestamp() -> str:
        return datetime.now().strftime("%Y%m%d_%H%M%S")
