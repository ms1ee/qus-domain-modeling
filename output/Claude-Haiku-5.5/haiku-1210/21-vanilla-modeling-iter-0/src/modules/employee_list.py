"""Employee list management: import, statistics, preview and query."""

import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


class EmployeeList:
    """Holds the imported employee records.

    Each record is a dict with keys: name, employee_id, score, tenure.
    """

    HEADER_NAMES = ("name", "姓名")
    FIELD_COUNT = 4
    PREVIEW_LIMIT = 10

    def __init__(self):
        self._employees = []
        self.source_file_name = None
        self.imported_at = None

    @property
    def total_count(self):
        return len(self._employees)

    def is_loaded(self):
        return bool(self._employees)

    def employees(self):
        """Return a shallow copy of the employee record list."""
        return [dict(e) for e in self._employees]

    def import_file(self, path, file_utils=None):
        """Import a CSV/TXT employee list. Raises EmployeeImportError on failure."""
        utils = file_utils if file_utils is not None else FileUtils()
        try:
            lines = utils.read_text_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"导入失败：找不到文件 '{path}'，导入已终止。")
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件（{exc}），导入已终止。")

        records = self.parse_lines(lines)
        self._employees = records
        self.source_file_name = os.path.basename(path)
        self.imported_at = datetime.now()
        return self.total_count

    def parse_lines(self, lines):
        """Parse raw text lines into employee records, validating every field."""
        rows = [(number, line.strip()) for number, line in enumerate(lines, start=1) if line.strip()]
        if not rows:
            raise EmployeeImportError("导入失败：文件为空，未找到任何员工记录，导入已终止。")

        first_fields = self._split(rows[0][1])
        if first_fields and first_fields[0].lower() in self.HEADER_NAMES:
            rows = rows[1:]

        records = []
        seen_ids = set()
        for line_no, text in rows:
            fields = self._split(text)
            if len(fields) < self.FIELD_COUNT:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行字段缺失（需要姓名、工号、参与积分、在职月数四个字段），导入已终止。"
                )
            if len(fields) > self.FIELD_COUNT:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行格式不正确（字段数超过{self.FIELD_COUNT}个），导入已终止。"
                )

            name, employee_id, points_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"导入失败：第{line_no}行姓名为空，导入已终止。")
            if not employee_id:
                raise EmployeeImportError(f"导入失败：第{line_no}行工号为空，导入已终止。")
            if len(employee_id) < 2 or any(ch.isspace() for ch in employee_id):
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行工号 '{employee_id}' 格式不正确（至少2位且不含空格），导入已终止。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"导入失败：第{line_no}行工号 '{employee_id}' 重复，导入已终止。")
            seen_ids.add(employee_id)

            points = self._parse_non_negative_int(points_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "在职月数")

            records.append({
                "name": name,
                "employee_id": employee_id,
                "score": points,
                "tenure": tenure,
            })

        if not records:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录，导入已终止。")
        return records

    @staticmethod
    def _split(text):
        if "\t" in text:
            parts = text.split("\t")
        else:
            parts = text.split(",")
        return [part.strip() for part in parts]

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_label):
        if not text:
            raise EmployeeImportError(f"导入失败：第{line_no}行{field_label}为空，导入已终止。")
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行{field_label} '{text}' 必须为整数，导入已终止。"
            )
        if value < 0:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行{field_label} '{text}' 不能为负数，导入已终止。"
            )
        return value

    @staticmethod
    def department_of(employee):
        """Department code is the first 2 digits/characters of the employee ID."""
        return str(employee["employee_id"])[:2]

    def get_statistics(self):
        """Return summary statistics as a dict."""
        total = len(self._employees)
        if total == 0:
            return None
        counts = Counter(self.department_of(e) for e in self._employees)
        departments = [(code, count, count / total) for code, count in sorted(counts.items())]
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self):
        stats = self.get_statistics()
        if stats is None:
            return "尚未导入员工名单。"
        lines = [
            "========== 名单统计 ==========",
            f"来源文件: {self.source_file_name}",
            f"导入时间: {self.imported_at.strftime('%Y-%m-%d %H:%M:%S')}",
            f"总人数: {stats['total']}",
            "部门人数占比（工号前2位）:",
        ]
        for code, count, ratio in stats["departments"]:
            lines.append(f"  部门 {code}: {count} 人 ({ratio * 100:.2f}%)")
        lines.append("参与积分分布:")
        lines.append(f"  最大值: {stats['score_max']}")
        lines.append(f"  最小值: {stats['score_min']}")
        lines.append(f"  平均值: {stats['score_avg']:.2f}")
        lines.append("==============================")
        return "\n".join(lines)

    def preview(self, order="asc"):
        """Return up to 10 records sorted by length of employment."""
        descending = (order == "desc")
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[:self.PREVIEW_LIMIT]]

    def find_by_id(self, employee_id):
        """Return the record matching the employee ID exactly, or None."""
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None

    @staticmethod
    def format_records(records):
        if not records:
            return "没有可显示的记录。"
        lines = []
        for index, emp in enumerate(records, start=1):
            lines.append(
                f"{index:>3}. 姓名: {emp['name']} | 工号: {emp['employee_id']} | "
                f"部门: {EmployeeList.department_of(emp)} | 积分: {emp['score']} | "
                f"在职月数: {emp['tenure']}"
            )
        return "\n".join(lines)
