"""File helpers: reading employee lists and writing text reports."""

import datetime
import os
import re
from typing import Dict, List


class FileUtils:
    """Utility helpers for file input and output."""

    HEADER_NAMES = {"name", "姓名"}

    def __init__(self, output_dir: str = "output") -> None:
        self.output_dir = output_dir

    # ------------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------------
    def read_lines(self, path: str) -> List[str]:
        """Read a text/CSV file and return its lines (UTF-8 first, then GBK)."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.read().splitlines()
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码，请使用 UTF-8 或 GBK 编码的文件。")

    @staticmethod
    def _split_fields(line: str) -> List[str]:
        """Split a line by comma, full-width comma, tab, or whitespace."""
        stripped = line.strip()
        if "," in stripped or "，" in stripped or "\t" in stripped:
            parts = re.split(r"\s*[,，\t]\s*", stripped)
        else:
            parts = stripped.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _parse_non_negative_int(value: str, label: str, line_no: int) -> int:
        try:
            number = int(value)
        except ValueError:
            raise ValueError(f"第{line_no}行的{label}必须为整数，实际为“{value}”。")
        if number < 0:
            raise ValueError(f"第{line_no}行的{label}不能为负数，实际为“{value}”。")
        return number

    def parse_employee_lines(self, lines: List[str]) -> List[Dict]:
        """Parse employee records. Each line: name, employee ID, points, tenure."""
        records: List[Dict] = []
        first_content_line = True
        for line_no, raw in enumerate(lines, start=1):
            if not raw.strip():
                continue
            fields = self._split_fields(raw)
            if first_content_line:
                first_content_line = False
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue  # optional header line

            if len(fields) != 4:
                raise ValueError(
                    f"第{line_no}行格式错误：每行必须包含 姓名、工号、参与积分、在职月数 "
                    f"四个字段，实际为 {len(fields)} 个字段。"
                )
            name, employee_id, score_text, tenure_text = fields
            if not name:
                raise ValueError(f"第{line_no}行缺少姓名字段。")
            if not employee_id:
                raise ValueError(f"第{line_no}行缺少工号字段。")
            if len(employee_id) < 2:
                raise ValueError(f"第{line_no}行工号长度不足，工号前两位用于部门划分。")
            if not score_text:
                raise ValueError(f"第{line_no}行缺少参与积分字段。")
            if not tenure_text:
                raise ValueError(f"第{line_no}行缺少在职月数字段。")

            score = self._parse_non_negative_int(score_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "在职月数", line_no)
            records.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": score,
                    "tenure": tenure,
                }
            )

        if not records:
            raise ValueError("文件中没有有效的员工记录。")
        return records

    # ------------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------------
    def write_text(self, path: str, content: str) -> str:
        """Write text content to a UTF-8 file, creating directories as needed."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return os.path.abspath(path)

    def make_output_path(self, prefix: str) -> str:
        """Create a timestamped TXT path inside the output directory."""
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"{prefix}_{timestamp}.txt")
