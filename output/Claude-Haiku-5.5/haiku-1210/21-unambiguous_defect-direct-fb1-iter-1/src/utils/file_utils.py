"""File reading, parsing and writing helpers."""

import os
from datetime import datetime
from typing import List, Dict, Any


class FileUtils:
    """Handles employee list parsing and TXT file output."""

    DEFAULT_OUTPUT_DIR = "output"
    HEADER_NAMES = {"name", "姓名"}

    def read_text(self, path: str) -> str:
        """Read a text file using UTF-8 (BOM tolerant)."""
        with open(path, "r", encoding="utf-8-sig") as f:
            return f.read()

    def write_text(self, path: str, content: str) -> str:
        """Write text content to a UTF-8 file, creating directories if needed."""
        abs_path = os.path.abspath(path)
        directory = os.path.dirname(abs_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(abs_path, "w", encoding="utf-8") as f:
            f.write(content)
        return abs_path

    def build_timestamped_path(self, prefix: str, extension: str = "txt",
                               directory: str = None) -> str:
        """Build a file path such as output/lottery_report_20240101_120000.txt."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{prefix}_{timestamp}.{extension}"
        return os.path.join(directory or self.DEFAULT_OUTPUT_DIR, filename)

    def parse_employee_file(self, path: str) -> List[Dict[str, Any]]:
        """Parse an employee CSV/text file.

        Each record must contain: name, employee ID, participation points
        (non-negative integer), and length of employment in months
        (non-negative integer). A header line is optional.
        Raises ValueError with a Chinese message on any problem.
        """
        try:
            text = self.read_text(path)
        except FileNotFoundError:
            raise ValueError(f"文件不存在：{path}")
        except UnicodeDecodeError:
            raise ValueError("文件编码错误，请使用 UTF-8 编码保存名单文件")
        except OSError as exc:
            raise ValueError(f"无法读取文件：{exc}")

        employees: List[Dict[str, Any]] = []
        seen_ids = set()
        first_record = True

        for lineno, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line)

            if first_record:
                first_record = False
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue

            if len(fields) < 4:
                raise ValueError(
                    f"第{lineno}行格式错误：缺少字段（需要：姓名, 工号, 参与积分, 工龄(月)），"
                    f"当前仅有 {len(fields)} 个字段"
                )
            if len(fields) > 4:
                raise ValueError(
                    f"第{lineno}行格式错误：字段过多（应为4个字段，当前为 {len(fields)} 个）"
                )

            name, emp_id, score_text, tenure_text = fields

            if not name:
                raise ValueError(f"第{lineno}行错误：姓名为空")
            if not emp_id:
                raise ValueError(f"第{lineno}行错误：工号为空")
            if not (emp_id.isdigit() and emp_id.isascii() and len(emp_id) >= 2):
                raise ValueError(f"第{lineno}行错误：工号格式不正确（应为至少2位的数字）：'{emp_id}'")
            if emp_id in seen_ids:
                raise ValueError(f"第{lineno}行错误：工号重复：'{emp_id}'")

            score = self._parse_non_negative_int(score_text, lineno, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, lineno, "工龄(月)")

            seen_ids.add(emp_id)
            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise ValueError("文件中没有有效的员工记录")
        return employees

    @staticmethod
    def _split_fields(line: str) -> List[str]:
        """Split a line by comma, tab, or whitespace."""
        line = line.replace("，", ",")
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [p.strip() for p in parts]

    @staticmethod
    def _parse_non_negative_int(value: str, lineno: int, field_name: str) -> int:
        if not value or not (value.isdigit() and value.isascii()):
            raise ValueError(
                f"第{lineno}行错误：{field_name}格式不正确，应为非负整数（当前值：'{value}'）"
            )
        return int(value)
