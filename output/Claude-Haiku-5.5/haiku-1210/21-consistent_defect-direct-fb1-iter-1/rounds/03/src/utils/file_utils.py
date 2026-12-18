"""File handling: employee list parsing and result file writing."""

import os
from datetime import datetime


class FileUtils:
    HEADER_WORDS = {
        "name", "employee_id", "employee id", "id", "score", "points", "tenure",
        "姓名", "工号", "员工编号", "积分", "参与积分", "工作年限", "工龄", "年限",
    }

    def read_employee_file(self, path):
        """Read and parse an employee CSV/text file. Raises ValueError/OSError."""
        path = str(path).strip().strip('"').strip("'")
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        with open(path, "r", encoding="utf-8-sig") as handle:
            lines = handle.read().splitlines()
        return self.parse_employee_lines(lines)

    def parse_employee_lines(self, lines):
        employees = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_data_line:
                first_data_line = False
                if self._is_header(fields):
                    continue

            if len(fields) < 4:
                raise ValueError(
                    f"第{line_no}行格式错误：缺少字段（需要姓名、工号、参与积分、工作年限四个字段）。"
                )
            if len(fields) > 4:
                raise ValueError(f"第{line_no}行格式错误：字段数量过多（应为四个字段）。")

            name, employee_id, score_text, tenure_text = fields
            if not name:
                raise ValueError(f"第{line_no}行格式错误：姓名不能为空。")
            if not employee_id:
                raise ValueError(f"第{line_no}行格式错误：工号不能为空。")
            if len(employee_id) < 2:
                raise ValueError(f"第{line_no}行格式错误：工号长度不足两位。")
            if employee_id in seen_ids:
                raise ValueError(f"第{line_no}行错误：工号 {employee_id} 重复。")
            try:
                score = int(score_text)
            except ValueError:
                raise ValueError(f"第{line_no}行格式错误：参与积分必须为整数。")
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise ValueError(f"第{line_no}行格式错误：工作年限必须为整数（月数）。")
            if tenure < 0:
                raise ValueError(f"第{line_no}行格式错误：工作年限不能为负数。")

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise ValueError("文件中没有有效的员工数据。")
        return employees

    def _split_fields(self, line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _is_header(self, fields):
        return any(field.lower() in self.HEADER_WORDS or field in self.HEADER_WORDS
                   for field in fields)

    def write_text(self, path, content):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def generate_result_filename(self, now=None):
        moment = now or datetime.now()
        name = moment.strftime("LotteryResults_%Y%m%d_%H%M%S.txt")
        return os.path.join(os.getcwd(), name)
