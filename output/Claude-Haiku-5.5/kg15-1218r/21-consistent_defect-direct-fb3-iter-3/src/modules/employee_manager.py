"""Employee list import, statistics, preview and query."""

import statistics
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []

    @property
    def employees(self):
        """A copy of the current employee list."""
        return list(self._employees)

    def import_file(self, path):
        """Import employees from a CSV/text file.

        Each record has four fields: name, employee ID, participation points
        (integer) and length of employment in months (integer).
        Raises EmployeeImportError with a Chinese message on failure.
        """
        try:
            lines = self._file_utils.read_text_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}，导入已终止。")
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"无法读取文件（{exc}），导入已终止。")
        self._employees = self.parse_lines(lines)
        return self.employees

    def parse_lines(self, lines):
        """Parse raw text lines into employee dictionaries."""
        records = []
        seen_ids = set()
        first_data_line = True
        for line_no, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line:
                continue
            parts = self._split_fields(line)
            if first_data_line:
                first_data_line = False
                # Optional header row: its points column is not an integer.
                if len(parts) >= 3 and not parts[2].isdigit():
                    continue
            if len(parts) < 4 or any(p == "" for p in parts[:4]):
                raise EmployeeImportError(f"第{line_no}行字段缺失或格式不正确，导入已终止。")
            if any(p != "" for p in parts[4:]):
                raise EmployeeImportError(f"第{line_no}行字段数量超出要求，导入已终止。")
            name, employee_id, score_text, tenure_text = parts[:4]
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(f"第{line_no}行工号格式不正确（工号前两位应为数字），导入已终止。")
            if not score_text.isdigit():
                raise EmployeeImportError(f"第{line_no}行参与积分必须为非负整数，导入已终止。")
            if not tenure_text.isdigit():
                raise EmployeeImportError(f"第{line_no}行工龄（月）必须为非负整数，导入已终止。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号 {employee_id} 重复，导入已终止。")
            seen_ids.add(employee_id)
            records.append({
                "name": name,
                "employee_id": employee_id,
                "score": int(score_text),
                "tenure": int(tenure_text),
            })
        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")
        return records

    @staticmethod
    def _split_fields(line):
        if "," in line:
            return [p.strip() for p in line.split(",")]
        if "\t" in line:
            return [p.strip() for p in line.split("\t")]
        return line.split()

    @staticmethod
    def department_of(employee):
        """Department code: the first two digits of the employee ID."""
        return employee["employee_id"][:2]

    def get_statistics(self):
        """Return summary statistics of the current employee list."""
        emps = self._employees
        total = len(emps)
        if total == 0:
            return {"total": 0, "departments": {}, "score": None}
        counts = Counter(self.department_of(e) for e in emps)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in emps]
        return {
            "total": total,
            "departments": departments,
            "score": {
                "max": max(scores),
                "min": min(scores),
                "avg": statistics.fmean(scores),
            },
        }

    def format_statistics(self):
        """Return a human-readable statistics summary."""
        stats = self.get_statistics()
        if stats["total"] == 0:
            return "No employee data loaded."
        lines = [
            "=== Employee Statistics ===",
            f"Total employees: {stats['total']}",
            "",
            "Department headcount ratios (dept = first 2 digits of employee ID):",
        ]
        for dept, info in stats["departments"].items():
            lines.append(f"  {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        score = stats["score"]
        lines += [
            "",
            "Participation points distribution:",
            f"  Maximum: {score['max']}",
            f"  Minimum: {score['min']}",
            f"  Average: {score['avg']:.2f}",
        ]
        return "\n".join(lines)

    def preview(self, order="asc"):
        """Return up to 10 records sorted by length of employment."""
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return [dict(e) for e in ordered[:self.PREVIEW_SIZE]]

    def query_by_id(self, employee_id):
        """Return the employee with the exact ID, or None if not found."""
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
