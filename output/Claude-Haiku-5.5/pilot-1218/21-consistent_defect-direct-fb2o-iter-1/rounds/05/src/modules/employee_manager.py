"""Employee list import, statistics, preview and query."""

from utils.file_utils import FileUtils
from utils.statistics import department_of


class EmployeeImportError(Exception):
    """Raised when the employee file is missing fields or malformed (message in Chinese)."""


class EmployeeManager:
    """Manages the employee list."""

    HEADER_NAMES = ("name", "姓名")
    HEADER_SCORES = ("score", "participation points", "积分", "参与积分")

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import employees from CSV/text file. Raises EmployeeImportError on bad data."""
        lines = self._file_utils.read_lines(path)
        self.employees = self.parse_lines(lines)
        return self.employees

    def parse_lines(self, lines):
        """Parse raw lines into employee dicts."""
        records = []
        seen_ids = set()
        first_record = True

        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            fields = self._split(line)

            if first_record and self._is_header(fields):
                first_record = False
                continue
            first_record = False

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{lineno}行字段缺失：需要包含姓名、工号、参与积分、工龄（月）四个字段，"
                    f"当前仅有 {len(fields)} 个字段。导入已终止。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{lineno}行格式不正确：字段数量超过四个（姓名、工号、参与积分、工龄）。导入已终止。"
                )

            name, emp_id, score_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{lineno}行字段缺失：姓名为空。导入已终止。")
            if not emp_id:
                raise EmployeeImportError(f"第{lineno}行字段缺失：工号为空。导入已终止。")
            if not score_text:
                raise EmployeeImportError(f"第{lineno}行字段缺失：参与积分为空。导入已终止。")
            if not tenure_text:
                raise EmployeeImportError(f"第{lineno}行字段缺失：工龄为空。导入已终止。")

            if len(emp_id) < 2 or not (emp_id[0].isdigit() and emp_id[1].isdigit()):
                raise EmployeeImportError(
                    f"第{lineno}行格式不正确：工号前两位必须为数字（用于识别部门）。导入已终止。"
                )

            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeImportError(
                    f"第{lineno}行格式不正确：参与积分必须为整数，当前为“{score_text}”。导入已终止。"
                )
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(
                    f"第{lineno}行格式不正确：工龄必须为整数（月），当前为“{tenure_text}”。导入已终止。"
                )

            if score < 0:
                raise EmployeeImportError(f"第{lineno}行格式不正确：参与积分不能为负数。导入已终止。")
            if tenure < 0:
                raise EmployeeImportError(f"第{lineno}行格式不正确：工龄不能为负数。导入已终止。")

            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{lineno}行工号重复：{emp_id}。导入已终止。")
            seen_ids.add(emp_id)

            records.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })

        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录。导入已终止。")
        return records

    def _split(self, line):
        if "," in line:
            parts = [p.strip() for p in line.split(",")]
        elif "\t" in line:
            parts = [p.strip() for p in line.split("\t")]
        else:
            # Whitespace separated: the last three tokens are ID, points, tenure;
            # everything before them forms the name (which may contain spaces).
            parts = [p.strip() for p in line.rsplit(None, 3)]
        return parts

    def _is_header(self, fields):
        if not fields:
            return False
        if fields[0].strip().lower() in self.HEADER_NAMES:
            return True
        if len(fields) >= 3 and fields[2].strip().lower() in self.HEADER_SCORES:
            return True
        return False

    # ------------------------------------------------------------- statistics
    def summary(self, employees=None):
        """Return summary statistics as a dict."""
        employees = self.employees if employees is None else employees
        total = len(employees)
        dept_counts = {}
        for e in employees:
            dept = department_of(e)
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        departments = {
            dept: {"count": count, "ratio": count / total if total else 0.0}
            for dept, count in sorted(dept_counts.items())
        }
        scores = [e["score"] for e in employees]
        score_stats = {
            "max": max(scores) if scores else 0,
            "min": min(scores) if scores else 0,
            "avg": sum(scores) / len(scores) if scores else 0.0,
        }
        return {
            "total": total,
            "departments": departments,
            "score": score_stats,
        }

    # ---------------------------------------------------------------- preview
    def preview(self, order="desc", limit=10, employees=None):
        """Top `limit` records sorted by tenure. order: 'asc' or 'desc'."""
        employees = self.employees if employees is None else employees
        reverse = order.lower() == "desc"
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=reverse)
        return ordered[:limit]

    # ------------------------------------------------------------------ query
    def find_by_id(self, employee_id, employees=None):
        """Return the employee with the given ID, or None."""
        employees = self.employees if employees is None else employees
        for e in employees:
            if e["employee_id"] == employee_id:
                return e
        return None
