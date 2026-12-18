"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils
from utils.stats import mean


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


_INT_RE = re.compile(r"^[+-]?\d+$")
_ID_RE = re.compile(r"^\d\d[0-9A-Za-z]*$")


def get_department(employee_id):
    """Department is parsed from the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Manages the employee list."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []

    # ------------------------------------------------------------------ import
    def import_from_file(self, path):
        """Import employees from a CSV/text file.

        Expected fields per line: name, employee ID, participation points
        (integer), length of employment in months (integer).
        Raises EmployeeImportError with a Chinese message on failure.
        """
        try:
            lines = self.file_utils.read_text_lines(path)
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件 '{path}': {exc}") from exc

        employees = []
        seen_ids = set()
        first_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_fields(line)

            if first_line:
                first_line = False
                if self._is_header(fields):
                    continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：每行必须包含姓名、工号、参与积分、工作年限四个字段"
                )
            name, employee_id, score_text, tenure_text = [f.strip() for f in fields]

            if not name or not employee_id or not score_text or not tenure_text:
                raise EmployeeImportError(
                    f"第{line_no}行缺少字段：姓名、工号、参与积分、工作年限均不能为空"
                )
            if not _ID_RE.match(employee_id):
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号前两位必须为数字（工号: {employee_id}）"
                )
            if not _INT_RE.match(score_text):
                raise EmployeeImportError(
                    f"第{line_no}行参与积分格式错误：必须为整数（当前值: {score_text}）"
                )
            if not _INT_RE.match(tenure_text):
                raise EmployeeImportError(
                    f"第{line_no}行工作年限格式错误：必须为整数月数（当前值: {tenure_text}）"
                )
            score = int(score_text)
            tenure = int(tenure_text)
            if score < 0:
                raise EmployeeImportError(f"第{line_no}行参与积分不能为负数")
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行工作年限不能为负数")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复: {employee_id}")
            seen_ids.add(employee_id)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录")

        self.employees = employees
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            return line.split(",")
        if "\t" in line:
            return line.split("\t")
        parts = line.split()
        if len(parts) > 4:
            # Names may contain spaces: the last three tokens are ID, points, tenure.
            return [" ".join(parts[:-3])] + parts[-3:]
        return parts

    @staticmethod
    def _is_header(fields):
        if not fields:
            return False
        first = fields[0].strip().lower()
        third = fields[2].strip().lower() if len(fields) > 2 else ""
        return first in ("name", "姓名") or third in ("points", "score", "积分", "参与积分")

    # -------------------------------------------------------------- statistics
    def compute_statistics(self, employees):
        total = len(employees)
        counts = Counter(get_department(e["employee_id"]) for e in employees)
        departments = {
            dept: {"count": count, "ratio": (count / total) if total else 0.0}
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": mean(scores) if scores else 0.0,
        }

    def print_statistics(self, employees):
        stats = self.compute_statistics(employees)
        print("\n==== Employee List Statistics ====")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios:")
        for dept, info in stats["departments"].items():
            print(f"  Dept {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    # ----------------------------------------------------------------- preview
    @staticmethod
    def preview(employees, descending=False, limit=10):
        """Top `limit` records sorted by length of employment."""
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def print_preview(self, employees, descending=False):
        records = self.preview(employees, descending=descending)
        order = "descending" if descending else "ascending"
        print(f"\n==== Preview: top {len(records)} by length of employment ({order}) ====")
        print(f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}")
        for idx, e in enumerate(records, start=1):
            print(f"{idx:<5}{e['name']:<16}{e['employee_id']:<14}"
                  f"{get_department(e['employee_id']):<6}{e['score']:<8}{e['tenure']:<10}")

    # ------------------------------------------------------------------- query
    @staticmethod
    def query(employees, employee_id):
        target = str(employee_id).strip()
        for e in employees:
            if e["employee_id"] == target:
                return e
        return None
