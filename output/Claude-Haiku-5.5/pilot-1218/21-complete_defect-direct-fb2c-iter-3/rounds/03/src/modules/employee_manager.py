"""Employee list management: import, statistics, preview and query."""

import os
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported. The message is in Chinese."""


def department_of(employee_id):
    """Department is parsed from the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeManager:
    PREVIEW_SIZE = 10
    HEADER_KEYWORDS = ("name", "姓名", "id", "编号", "points", "积分", "tenure", "司龄", "工龄", "月")

    def __init__(self):
        self._file_utils = FileUtils()
        self._employees = []

    @property
    def employees(self):
        return self._employees

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import a CSV/text employee file. Raises EmployeeImportError on any problem."""
        path = (path or "").strip().strip('"').strip("'")
        if not self._file_utils.file_exists(path):
            raise EmployeeImportError(f"文件不存在：{path}，导入已终止。")
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}，导入已终止。")
        employees = self.parse_lines(lines)
        self._employees = employees
        return employees

    def parse_lines(self, lines):
        rows = [(number, raw.strip()) for number, raw in enumerate(lines, start=1) if raw.strip()]
        if not rows:
            raise EmployeeImportError("文件内容为空，导入已终止。")

        employees = []
        seen_ids = set()
        for position, (line_no, text) in enumerate(rows):
            fields = self._split_fields(text)
            if position == 0 and self._is_header(fields):
                continue
            if len(fields) != 4 or any(field == "" for field in fields):
                raise EmployeeImportError(
                    f"第{line_no}行数据缺失或格式不正确：每行必须包含姓名、员工编号、"
                    f"参与积分（整数）、司龄（月，整数）四个字段。导入已终止。"
                )
            name, employee_id, score_text, tenure_text = fields
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行员工编号重复：{employee_id}。导入已终止。")
            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"第{line_no}行员工编号格式不正确（至少需要2位，用于解析部门）。导入已终止。"
                )
            score = self._parse_non_negative_int(score_text)
            if score is None:
                raise EmployeeImportError(f"第{line_no}行参与积分格式不正确（必须为非负整数）。导入已终止。")
            tenure = self._parse_non_negative_int(tenure_text)
            if tenure is None:
                raise EmployeeImportError(f"第{line_no}行司龄格式不正确（必须为非负整数）。导入已终止。")
            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工数据，导入已终止。")
        return employees

    def _split_fields(self, text):
        text = text.replace("，", ",")
        if "," in text:
            parts = text.split(",")
        elif "\t" in text:
            parts = text.split("\t")
        elif ";" in text:
            parts = text.split(";")
        else:
            parts = text.split()
        return [part.strip() for part in parts]

    def _is_header(self, fields):
        lowered = [field.lower() for field in fields]
        return any(keyword.lower() in field for field in lowered for keyword in self.HEADER_KEYWORDS)

    @staticmethod
    def _parse_non_negative_int(value):
        try:
            number = int(value)
        except (TypeError, ValueError):
            return None
        return number if number >= 0 else None

    # ------------------------------------------------------------- statistics
    def print_statistics(self):
        employees = self._employees
        if not employees:
            print("暂无员工数据，请先导入员工名单。")
            return
        total = len(employees)
        print("=" * 50)
        print("员工名单统计信息")
        print("=" * 50)
        print(f"员工总人数: {total}")
        counts = Counter(department_of(e["employee_id"]) for e in employees)
        print("部门人数及占比:")
        for dept in sorted(counts):
            ratio = counts[dept] / total * 100
            print(f"  部门 {dept}: {counts[dept]} 人 ({ratio:.2f}%)")
        scores = [e["score"] for e in employees]
        print(
            f"参与积分 - 最大值: {max(scores)}  最小值: {min(scores)}  "
            f"平均值: {sum(scores) / total:.2f}"
        )

    # ---------------------------------------------------------- preview/query
    def preview(self, descending=True):
        """Print the top 10 records sorted by length of employment (tenure)."""
        if not self._employees:
            print("暂无员工数据，请先导入员工名单。")
            return
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        order_text = "降序" if descending else "升序"
        print(f"按司龄{order_text}排列的前 {self.PREVIEW_SIZE} 条记录:")
        print(f"{'序号':<6}{'姓名':<12}{'员工编号':<12}{'部门':<6}{'积分':<8}{'司龄(月)':<10}")
        for index, emp in enumerate(ordered[: self.PREVIEW_SIZE], start=1):
            print(
                f"{index:<6}{emp['name']:<12}{emp['employee_id']:<12}"
                f"{department_of(emp['employee_id']):<6}{emp['score']:<8}{emp['tenure']:<10}"
            )

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        employee_id = (employee_id or "").strip()
        for emp in self._employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None
