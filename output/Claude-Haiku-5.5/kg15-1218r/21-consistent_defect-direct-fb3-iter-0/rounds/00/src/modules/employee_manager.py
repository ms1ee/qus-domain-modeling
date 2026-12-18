"""Employee list management: import, statistics, preview and query."""

import re
from collections import Counter
from typing import Dict, List, Optional

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee file is missing fields or has an invalid format."""


class EmployeeManager:
    """Stores the employee list and provides management operations."""

    FIELD_SEPARATOR = re.compile(r"[,\t，;；]")
    HEADER_KEYWORDS = ("name", "employee", "姓名", "员工", "工号")

    def __init__(self) -> None:
        self.employees: List[Dict] = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> int:
        """Import employees from a CSV/text file.

        The whole file is validated before the stored list is replaced.
        Returns the number of imported employees.
        Raises EmployeeImportError (with a Chinese message) on any format problem.
        """
        lines = self._file_utils.read_lines(path)
        records = self.parse_lines(lines)
        self.employees = records
        return len(records)

    def parse_lines(self, lines: List[str]) -> List[Dict]:
        """Parse raw text lines into employee dictionaries."""
        records: List[Dict] = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in self.FIELD_SEPARATOR.split(line)]

            if first_data_line and self._looks_like_header(parts):
                first_data_line = False
                continue
            first_data_line = False

            if len(parts) != 4:
                raise EmployeeImportError(
                    f"错误：第{line_no}行格式不正确，应包含4个字段（姓名、员工编号、参与积分、工龄月数），"
                    f"实际为{len(parts)}个字段。导入已终止。"
                )

            name, employee_id, score_text, tenure_text = parts

            if not name:
                raise EmployeeImportError(f"错误：第{line_no}行缺少姓名字段。导入已终止。")
            if not employee_id:
                raise EmployeeImportError(f"错误：第{line_no}行缺少员工编号字段。导入已终止。")
            if not employee_id.isdigit() or len(employee_id) < 2:
                raise EmployeeImportError(
                    f"错误：第{line_no}行员工编号格式不正确（需为至少2位数字）。导入已终止。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"错误：第{line_no}行员工编号 {employee_id} 重复。导入已终止。")
            if not score_text:
                raise EmployeeImportError(f"错误：第{line_no}行缺少参与积分字段。导入已终止。")
            if not tenure_text:
                raise EmployeeImportError(f"错误：第{line_no}行缺少工龄（月数）字段。导入已终止。")

            score = self._parse_non_negative_int(score_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄（月数）")

            seen_ids.add(employee_id)
            records.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not records:
            raise EmployeeImportError("错误：文件中没有有效的员工数据。导入已终止。")
        return records

    def _looks_like_header(self, parts: List[str]) -> bool:
        joined = " ".join(parts).lower()
        return any(keyword in joined for keyword in self.HEADER_KEYWORDS)

    @staticmethod
    def _parse_non_negative_int(text: str, line_no: int, field: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(f"错误：第{line_no}行{field}必须为整数。导入已终止。")
        if value < 0:
            raise EmployeeImportError(f"错误：第{line_no}行{field}不能为负数。导入已终止。")
        return value

    # -------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee_id: str) -> str:
        """Department code is the first 2 digits of the employee ID."""
        return employee_id[:2]

    def get_statistics(self) -> Dict:
        """Return summary statistics for the imported list."""
        total = len(self.employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": 0,
                "score_min": 0,
                "score_avg": 0.0,
            }
        counts = Counter(self.department_of(e["employee_id"]) for e in self.employees)
        departments = {
            dept: {"count": count, "ratio": count / total * 100.0}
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
        """Human-readable summary statistics."""
        stats = self.get_statistics()
        if stats["total"] == 0:
            return "No employee data loaded."
        lines = [
            "=== Employee List Statistics ===",
            f"Total employees: {stats['total']}",
            "Department headcount ratios:",
        ]
        for dept, info in stats["departments"].items():
            lines.append(f"  Dept {dept}: {info['count']} ({info['ratio']:.2f}%)")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {stats['score_max']}")
        lines.append(f"  Minimum: {stats['score_min']}")
        lines.append(f"  Average: {stats['score_avg']:.2f}")
        return "\n".join(lines)

    # ----------------------------------------------------------- preview/query
    def preview(self, order: str = "desc", limit: int = 10) -> List[Dict]:
        """Top records sorted by length of employment.

        order: "asc" for ascending or "desc" for descending.
        """
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ordered[:limit]

    def find_by_id(self, employee_id: str) -> Optional[Dict]:
        """Precise employee query by employee ID."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
