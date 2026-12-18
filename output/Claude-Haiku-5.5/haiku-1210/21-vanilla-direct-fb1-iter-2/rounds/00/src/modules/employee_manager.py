"""Employee list import, statistics, preview and query."""

from __future__ import annotations

from collections import Counter
from typing import Dict, List, Optional

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee file cannot be imported."""


def department_of(employee_id: str) -> str:
    """Department code is the first 2 characters of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Manages the employee list used by the lottery."""

    PREVIEW_SIZE = 10
    HEADER_KEYWORDS = ("name", "姓名", "工号", "employee")

    def __init__(self) -> None:
        self.employees: List[Dict] = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> int:
        """Import employees from a CSV/text file.

        Each line: name, employee ID, participation points (int),
        length of employment in months (int). Separators: comma, tab or spaces.
        On any error an EmployeeImportError (Chinese message) is raised and the
        current employee list is left unchanged. Returns the number imported.
        """
        try:
            content = self._file_utils.read_text_file(path)
        except OSError:
            raise EmployeeImportError("无法读取文件，请检查文件路径是否正确，导入终止。")

        lines = [
            (line_no, line.strip())
            for line_no, line in enumerate(content.splitlines(), 1)
            if line.strip()
        ]
        if not lines:
            raise EmployeeImportError("文件为空，导入终止。")

        parsed: List[Dict] = []
        seen_ids = set()
        for position, (line_no, line) in enumerate(lines):
            if position == 0 and any(k in line.lower() for k in self.HEADER_KEYWORDS):
                continue  # header line

            parts = self._split(line)
            if len(parts) < 4 or any(part == "" for part in parts[:4]):
                raise EmployeeImportError(
                    f"第{line_no}行字段缺失（需要：姓名、工号、参与积分、工龄月数），导入终止。"
                )
            if len(parts) > 4:
                raise EmployeeImportError(f"第{line_no}行格式错误（字段过多），导入终止。")

            name, employee_id, score_text, tenure_text = parts
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误（工号前两位应为数字部门代码），导入终止。"
                )
            if not self._is_non_negative_int(score_text):
                raise EmployeeImportError(f"第{line_no}行参与积分格式错误（应为非负整数），导入终止。")
            if not self._is_non_negative_int(tenure_text):
                raise EmployeeImportError(f"第{line_no}行工龄格式错误（应为非负整数月数），导入终止。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{employee_id}，导入终止。")
            seen_ids.add(employee_id)

            parsed.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": int(score_text),
                    "tenure": int(tenure_text),
                }
            )

        if not parsed:
            raise EmployeeImportError("文件中没有有效记录，导入终止。")

        self.employees = parsed
        return len(parsed)

    @staticmethod
    def _split(line: str) -> List[str]:
        line = line.replace("，", ",")
        if "," in line:
            return [p.strip() for p in line.split(",")]
        if "\t" in line:
            return [p.strip() for p in line.split("\t")]
        return line.split()

    @staticmethod
    def _is_non_negative_int(text: str) -> bool:
        return text.isdigit()

    # -------------------------------------------------------------- statistics
    def get_statistics(self) -> Dict:
        """Return summary statistics of the loaded employee list."""
        total = len(self.employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": 0,
                "score_min": 0,
                "score_avg": 0.0,
            }
        counts = Counter(department_of(e["employee_id"]) for e in self.employees)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": round(sum(scores) / total, 2),
        }

    def format_statistics(self) -> str:
        """Return a human-readable statistics summary."""
        stats = self.get_statistics()
        if stats["total"] == 0:
            return "No employee data loaded."
        lines = [
            "=== Employee Statistics ===",
            f"Total employees: {stats['total']}",
            "Department headcount ratios:",
        ]
        for dept, info in stats["departments"].items():
            lines.append(f"  Dept {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        lines.append(
            f"Participation points - max: {stats['score_max']}, "
            f"min: {stats['score_min']}, avg: {stats['score_avg']}"
        )
        return "\n".join(lines)

    # ----------------------------------------------------------- preview/query
    def preview(self, descending: bool = True) -> List[Dict]:
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[: self.PREVIEW_SIZE]]

    def query_by_id(self, employee_id: str) -> Optional[Dict]:
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
