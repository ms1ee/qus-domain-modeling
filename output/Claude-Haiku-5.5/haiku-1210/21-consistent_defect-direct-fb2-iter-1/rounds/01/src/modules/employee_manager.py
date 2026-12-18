"""Employee list management: import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee file cannot be imported (message is in Chinese)."""


class EmployeeManager:
    """Manages the employee list used by the lottery."""

    PREVIEW_SIZE = 10
    FIELD_COUNT = 4

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    @property
    def employees(self):
        """Return a copy of the employee records."""
        return [dict(e) for e in self._employees]

    def has_employees(self):
        return bool(self._employees)

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import employees from a CSV/text file.

        Expected fields per line: name, employee ID, participation points (int),
        length of employment in months (int). Returns the number of imported
        records. Raises EmployeeImportError (Chinese message) on any problem.
        """
        try:
            lines = self._file_utils.read_lines(path)
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件，导入已终止：{exc}") from exc
        employees = self.parse_lines(lines)
        self._employees = employees
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw text lines into employee records with validation."""
        records = []
        seen_ids = set()
        line_no = 0
        non_empty_seen = 0
        for raw in lines:
            line_no += 1
            text = raw.strip().lstrip("\ufeff").strip()
            if not text:
                continue
            non_empty_seen += 1
            fields = self._split_fields(text)

            if non_empty_seen == 1 and self._is_header(fields):
                continue

            if len(fields) < self.FIELD_COUNT:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段缺失，需要包含姓名、员工编号、参与积分、工龄（月）四个字段，导入已终止。"
                )
            if len(fields) > self.FIELD_COUNT:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段过多，需要且仅需包含四个字段，导入已终止。"
                )

            name, employee_id, score_text, tenure_text = fields
            if not name or not employee_id or not score_text or not tenure_text:
                raise EmployeeImportError(
                    f"第{line_no}行缺少必要字段（姓名、员工编号、参与积分、工龄），导入已终止。"
                )
            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"第{line_no}行员工编号格式不正确（至少需要2位以解析部门），导入已终止。"
                )
            try:
                score = int(score_text)
            except ValueError as exc:
                raise EmployeeImportError(
                    f"第{line_no}行参与积分必须为整数，导入已终止。"
                ) from exc
            try:
                tenure = int(tenure_text)
            except ValueError as exc:
                raise EmployeeImportError(
                    f"第{line_no}行工龄（月）必须为整数，导入已终止。"
                ) from exc
            if score < 0 or tenure < 0:
                raise EmployeeImportError(
                    f"第{line_no}行参与积分或工龄不能为负数，导入已终止。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行员工编号重复（{employee_id}），导入已终止。"
                )
            seen_ids.add(employee_id)
            records.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")
        return records

    @staticmethod
    def _split_fields(text):
        if "\t" in text:
            parts = text.split("\t")
        else:
            parts = text.replace("，", ",").split(",")
        return [p.strip() for p in parts]

    @staticmethod
    def _is_header(fields):
        """A first line whose points/tenure columns are not integers is treated as a header."""
        if len(fields) != EmployeeManager.FIELD_COUNT:
            return False
        score_text, tenure_text = fields[2], fields[3]
        return not _is_int(score_text) and not _is_int(tenure_text)

    # -------------------------------------------------------------- statistics
    def statistics(self):
        """Return summary statistics as a dict."""
        total = len(self._employees)
        if total == 0:
            return {"total": 0, "departments": {}, "score_max": None,
                    "score_min": None, "score_avg": None}
        dept_counts = Counter(e["employee_id"][:2] for e in self._employees)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(dept_counts.items())
        }
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self):
        stats = self.statistics()
        if stats["total"] == 0:
            return "No employee data loaded."
        lines = [
            "=== Employee Statistics ===",
            f"Total employees: {stats['total']}",
            "Department headcount ratios (first 2 digits of employee ID):",
        ]
        for dept, info in stats["departments"].items():
            lines.append(
                f"  Department {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)"
            )
        lines.append(
            f"Participation points: max {stats['score_max']} | "
            f"min {stats['score_min']} | avg {stats['score_avg']:.2f}"
        )
        return "\n".join(lines)

    # ----------------------------------------------------------------- preview
    def preview(self, descending=False):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[: self.PREVIEW_SIZE]]

    def format_preview(self, descending=False):
        records = self.preview(descending)
        if not records:
            return "No employee data loaded."
        order = "descending" if descending else "ascending"
        lines = [f"=== Preview: top {len(records)} by tenure ({order}) ==="]
        for index, e in enumerate(records, start=1):
            lines.append(
                f"{index:>2}. {e['name']} | ID: {e['employee_id']} | "
                f"Points: {e['score']} | Tenure: {e['tenure']} months"
            )
        return "\n".join(lines)

    # ------------------------------------------------------------------- query
    def find_by_id(self, employee_id):
        """Return the employee with the exact ID, or None."""
        key = employee_id.strip()
        for employee in self._employees:
            if employee["employee_id"] == key:
                return dict(employee)
        return None


def _is_int(text):
    try:
        int(text)
        return True
    except ValueError:
        return False
