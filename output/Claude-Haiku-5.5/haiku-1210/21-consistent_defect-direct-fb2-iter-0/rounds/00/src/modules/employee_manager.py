import os
from collections import Counter

from utils.file_utils import FileUtils

HEADER_KEYWORDS = ("name", "employee", "score", "tenure", "points", "姓名", "工号", "积分", "工龄")
FIELD_LABELS = ("姓名", "工号", "参与积分", "工龄月数")


def get_department(employee_id):
    """Department is the first two digits of the employee ID."""
    return str(employee_id)[:2]


def _is_int(text):
    try:
        int(text)
        return True
    except (TypeError, ValueError):
        return False


class EmployeeManager:
    """Imports, summarizes, previews and queries the employee list."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    def import_file(self, path):
        if not os.path.isfile(path):
            raise ValueError(f"文件不存在：{path}")
        try:
            text = self._file_utils.read_text(path)
        except (UnicodeDecodeError, OSError) as exc:
            raise ValueError(f"无法读取文件：{exc}")
        self.employees = self.parse_text(text)
        return self.employees

    def parse_text(self, text):
        raw_lines = [
            (lineno, raw.strip())
            for lineno, raw in enumerate(text.splitlines(), start=1)
            if raw.strip()
        ]
        if not raw_lines:
            raise ValueError("文件为空，导入已终止。")

        if self._is_header(raw_lines[0][1]):
            raw_lines = raw_lines[1:]
        if not raw_lines:
            raise ValueError("文件中没有员工数据，导入已终止。")

        employees = []
        seen_ids = set()
        for lineno, line in raw_lines:
            parts = self._split_line(line)
            if len(parts) > 4:
                raise ValueError(
                    f"第{lineno}行格式错误：字段数量超过4个（应为：姓名,工号,参与积分,工龄月数）。导入已终止。"
                )
            padded = parts + [""] * (4 - len(parts))
            for label, value in zip(FIELD_LABELS, padded):
                if value == "":
                    raise ValueError(f"第{lineno}行缺少字段“{label}”，导入已终止。")

            name, employee_id, score_text, tenure_text = padded[:4]

            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise ValueError(
                    f"第{lineno}行工号格式错误：工号前两位必须为数字（用于识别部门）。导入已终止。"
                )
            if employee_id in seen_ids:
                raise ValueError(f"第{lineno}行工号重复：{employee_id}。导入已终止。")
            seen_ids.add(employee_id)

            score = self._parse_non_negative_int(score_text, lineno, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, lineno, "工龄月数")

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })
        return employees

    @staticmethod
    def _split_line(line):
        line = line.replace("，", ",")
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [p.strip() for p in parts]

    def _is_header(self, line):
        parts = self._split_line(line)
        if len(parts) < 3:
            return False
        return (not _is_int(parts[2])) and any(k in line.lower() for k in HEADER_KEYWORDS)

    @staticmethod
    def _parse_non_negative_int(text, lineno, label):
        try:
            value = int(text)
        except ValueError:
            raise ValueError(f"第{lineno}行字段“{label}”必须为整数（当前值：{text}）。导入已终止。")
        if value < 0:
            raise ValueError(f"第{lineno}行字段“{label}”不能为负数（当前值：{text}）。导入已终止。")
        return value

    @staticmethod
    def summarize(employees):
        total = len(employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": 0,
                "score_min": 0,
                "score_avg": 0.0,
            }
        counts = Counter(get_department(e["employee_id"]) for e in employees)
        departments = {d: (c, c / total * 100.0) for d, c in sorted(counts.items())}
        scores = [e["score"] for e in employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_statistics(self, employees):
        stats = self.summarize(employees)
        print("\n========== 员工名单统计 ==========")
        print(f"总人数：{stats['total']}")
        print("部门人数占比（按工号前两位）：")
        for dept, (count, pct) in stats["departments"].items():
            print(f"  部门 {dept}: {count} 人 ({pct:.2f}%)")
        print("参与积分分布：")
        print(f"  最大值：{stats['score_max']}")
        print(f"  最小值：{stats['score_min']}")
        print(f"  平均值：{stats['score_avg']:.2f}")
        print("==================================\n")

    def preview(self, employees, descending=False):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    @staticmethod
    def query(employees, employee_id):
        target = str(employee_id).strip()
        for employee in employees:
            if employee["employee_id"] == target:
                return employee
        return None
