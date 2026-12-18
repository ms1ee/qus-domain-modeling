"""File handling helpers: employee list import and TXT report output."""

import csv
import os
from datetime import datetime


class FileUtils:
    """Reads employee lists and writes TXT result files."""

    OUTPUT_DIR = "output"
    REQUIRED_FIELDS = 4
    HEADER_NAMES = {"name", "姓名"}

    def read_employee_file(self, path):
        """Read an employee CSV/TXT file.

        Each record must contain: name, employee ID, participation points
        (integer), and length of employment in months (integer).
        Returns a list of dicts with keys: name, employee_id, score, tenure.
        Raises ValueError with a Chinese message when the import fails.
        """
        if not path or not os.path.isfile(path):
            raise ValueError(f"文件不存在：{path}")

        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except UnicodeDecodeError:
            raise ValueError("文件编码无效，请使用 UTF-8 编码")
        except OSError as exc:
            raise ValueError(f"无法读取文件：{exc}")

        employees = []
        seen_ids = set()
        first_row = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue

            fields = self._split_fields(line)

            if first_row:
                first_row = False
                if fields and fields[0].strip().lower() in self.HEADER_NAMES:
                    continue

            if len(fields) != self.REQUIRED_FIELDS:
                raise ValueError(
                    f"第{line_no}行格式错误：必须包含姓名、工号、参与积分、在职月数四个字段"
                )

            if any(not field for field in fields):
                raise ValueError(f"第{line_no}行存在缺失字段，请检查姓名、工号、参与积分、在职月数")

            name, employee_id, points_text, tenure_text = fields

            score = self._parse_int(points_text)
            if score is None or score < 0:
                raise ValueError(f"第{line_no}行参与积分必须为非负整数")

            tenure = self._parse_int(tenure_text)
            if tenure is None or tenure < 0:
                raise ValueError(f"第{line_no}行在职月数必须为非负整数")

            if employee_id in seen_ids:
                raise ValueError(f"第{line_no}行工号重复：{employee_id}")
            seen_ids.add(employee_id)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise ValueError("文件中没有有效的员工记录")

        return employees

    def write_text_file(self, path, content):
        """Write text content to a UTF-8 file. Returns the absolute path."""
        absolute = os.path.abspath(path)
        directory = os.path.dirname(absolute)
        os.makedirs(directory, exist_ok=True)
        with open(absolute, "w", encoding="utf-8") as handle:
            handle.write(content)
        return absolute

    def build_output_path(self, prefix):
        """Build a timestamped TXT output path inside the output directory."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.OUTPUT_DIR, f"{prefix}_{timestamp}.txt")

    @staticmethod
    def _split_fields(line):
        if "\t" in line:
            parts = line.split("\t")
        elif "," in line:
            parts = next(csv.reader([line]))
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _parse_int(text):
        try:
            return int(text)
        except (TypeError, ValueError):
            return None
