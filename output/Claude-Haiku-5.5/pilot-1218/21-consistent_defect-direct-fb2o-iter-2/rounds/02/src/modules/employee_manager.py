"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


class EmployeeManager:
    """Manages the employee list imported from CSV/text files."""

    HEADER_KEYWORDS = ("name", "姓名", "工号", "employee", "积分", "points", "工龄", "tenure")

    def __init__(self, file_utils: FileUtils = None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []

    @property
    def employees(self) -> list:
        return list(self._employees)

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> list:
        """Import an employee list. Raises EmployeeImportError on any problem.

        Expected format per line: 姓名,工号,参与积分,工龄(月)
        Separators may be comma, tab, or whitespace. A header line is skipped.
        """
        path = (path or "").strip()
        if not path or not self._file_utils.file_exists(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            lines = self._file_utils.read_lines(path)
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc
        employees = self.parse_lines(lines)
        self._employees = employees
        return list(employees)

    def parse_lines(self, lines: list) -> list:
        rows = [(lineno, line.strip()) for lineno, line in enumerate(lines, start=1) if line.strip()]
        if not rows:
            raise EmployeeImportError("文件为空，未导入任何员工记录。")

        records = []
        seen_ids = set()
        for position, (lineno, line) in enumerate(rows):
            fields = self._split(line)
            if position == 0 and self._is_header(fields):
                continue
            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{lineno}行字段缺失：每行必须包含姓名、工号、参与积分、工龄（月）四个字段。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：字段数量超过四个（姓名、工号、参与积分、工龄）。"
                )
            name, emp_id, score_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{lineno}行字段缺失：姓名为空。")
            if not emp_id:
                raise EmployeeImportError(f"第{lineno}行字段缺失：工号为空。")
            if not score_text:
                raise EmployeeImportError(f"第{lineno}行字段缺失：参与积分为空。")
            if not tenure_text:
                raise EmployeeImportError(f"第{lineno}行字段缺失：工龄为空。")
            if not re.fullmatch(r"\d{2,}", emp_id):
                raise EmployeeImportError(f"第{lineno}行格式错误：工号必须为至少两位的数字。")
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{lineno}行格式错误：工号 {emp_id} 重复。")
            score = self._parse_int(score_text, lineno, "参与积分")
            tenure = self._parse_int(tenure_text, lineno, "工龄（月）")
            if score < 0 or tenure < 0:
                raise EmployeeImportError(f"第{lineno}行格式错误：参与积分和工龄不能为负数。")
            seen_ids.add(emp_id)
            records.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })
        if not records:
            raise EmployeeImportError("未找到有效的员工记录。")
        return records

    @staticmethod
    def _split(line: str) -> list:
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _is_header(self, fields: list) -> bool:
        if len(fields) < 3:
            return False
        if len(fields) >= 2 and re.fullmatch(r"\d+", fields[1] or ""):
            return False
        lowered = [field.lower() for field in fields]
        return any(keyword in field for field in lowered for keyword in self.HEADER_KEYWORDS)

    @staticmethod
    def _parse_int(text: str, lineno: int, label: str) -> int:
        if not re.fullmatch(r"[+-]?\d+", text):
            raise EmployeeImportError(f"第{lineno}行格式错误：{label}必须为整数，当前值为“{text}”。")
        return int(text)

    # -------------------------------------------------------------- statistics
    def get_statistics(self) -> dict:
        total = len(self._employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": None,
                "score_min": None,
                "score_avg": None,
            }
        counts = Counter(self.department_of(e["employee_id"]) for e in self._employees)
        departments = {
            dept: {"count": count, "ratio": count / total * 100.0}
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self) -> str:
        stats = self.get_statistics()
        lines = ["========== 员工名单统计 =========="]
        lines.append(f"员工总人数：{stats['total']}")
        if stats["total"] == 0:
            lines.append("暂无员工数据。")
            return "\n".join(lines)
        lines.append("部门人数占比（工号前两位为部门代码）：")
        for dept, info in stats["departments"].items():
            lines.append(f"  部门 {dept}：{info['count']} 人，占比 {info['ratio']:.2f}%")
        lines.append("参与积分分布：")
        lines.append(f"  最高：{stats['score_max']}")
        lines.append(f"  最低：{stats['score_min']}")
        lines.append(f"  平均：{stats['score_avg']:.2f}")
        return "\n".join(lines)

    @staticmethod
    def department_of(employee_id: str) -> str:
        return str(employee_id)[:2]

    # ------------------------------------------------------------ preview/query
    def preview(self, order: str = "desc", limit: int = 10) -> list:
        """Return up to `limit` records sorted by length of employment."""
        if order not in ("asc", "desc"):
            raise ValueError("排序方式必须为 asc 或 desc。")
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ordered[:limit]

    def find_by_id(self, employee_id: str):
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
