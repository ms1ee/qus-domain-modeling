"""Employee list management: import, statistics, preview and query."""

from collections import Counter
from statistics import mean

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


class EmployeeManager:
    """Manages the employee list used for the lottery."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import a CSV/TXT employee file and return the number of records.

        Expected columns: name, employee ID, participation points, tenure (months).
        Raises EmployeeImportError with a Chinese message on failure.
        """
        try:
            lines = self._file_utils.read_text_lines(path)
        except (OSError, ValueError) as error:
            raise EmployeeImportError(f"无法读取文件：{error}")

        records = []
        seen_ids = set()
        first_row = True
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            fields = self._split(text)
            if first_row:
                first_row = False
                if self._looks_like_header(fields):
                    continue
            record = self._parse_record(line_no, fields)
            if record["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行：工号 {record['employee_id']} 重复。"
                )
            seen_ids.add(record["employee_id"])
            records.append(record)

        if not records:
            raise EmployeeImportError("文件中没有有效的员工数据。")

        self.employees = records
        return len(records)

    @staticmethod
    def _split(text):
        if "," in text:
            parts = text.split(",")
        elif "\t" in text:
            parts = text.split("\t")
        else:
            parts = text.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _is_int(value):
        try:
            int(value)
            return True
        except (TypeError, ValueError):
            return False

    def _looks_like_header(self, fields):
        return (
            len(fields) >= 4
            and not self._is_int(fields[2])
            and not self._is_int(fields[3])
        )

    def _parse_record(self, line_no, fields):
        if len(fields) < 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：缺少必要字段（需包含姓名、工号、参与积分、工龄），"
                f"当前仅有 {len(fields)} 个字段。"
            )
        if len(fields) > 4:
            raise EmployeeImportError(f"第{line_no}行格式错误：字段数量超过 4 个。")

        name, employee_id, score_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"第{line_no}行缺少姓名。")
        if not employee_id:
            raise EmployeeImportError(f"第{line_no}行缺少工号。")
        if len(employee_id) < 2:
            raise EmployeeImportError(f"第{line_no}行工号长度不足，无法解析部门（至少需要 2 位）。")
        if not self._is_int(score_text) or int(score_text) < 0:
            raise EmployeeImportError(f"第{line_no}行参与积分必须为非负整数。")
        if not self._is_int(tenure_text) or int(tenure_text) < 0:
            raise EmployeeImportError(f"第{line_no}行工龄必须为非负整数（单位：月）。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": int(score_text),
            "tenure": int(tenure_text),
        }

    # ------------------------------------------------------------- statistics
    @staticmethod
    def get_department(employee):
        """Department is parsed from the first 2 characters of the employee ID."""
        return str(employee["employee_id"])[:2]

    def get_summary_lines(self):
        """Return summary statistics lines for the imported list."""
        if not self.employees:
            return ["暂无员工数据，请先导入名单。"]
        total = len(self.employees)
        dept_counter = Counter(self.get_department(e) for e in self.employees)
        scores = [e["score"] for e in self.employees]

        lines = [f"员工总人数：{total}", "部门人数占比："]
        for dept in sorted(dept_counter):
            count = dept_counter[dept]
            lines.append(f"  部门 {dept}：{count} 人（{count / total * 100:.2f}%）")
        lines.append(
            f"参与积分分布 - 最大值：{max(scores)}  最小值：{min(scores)}  平均值：{mean(scores):.2f}"
        )
        return lines

    # ---------------------------------------------------------- preview/query
    def preview(self, descending=False):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
