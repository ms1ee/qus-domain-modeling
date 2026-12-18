"""Employee list import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class ImportValidationError(Exception):
    """Raised when an employee file cannot be imported."""


HEADER_NAME_HINTS = ("name", "姓名")
HEADER_SCORE_HINTS = ("points", "score", "参与积分", "积分")


class EmployeeManager:
    """Imports and manages the employee list."""

    def __init__(self):
        self.employees: list[dict] = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def load_from_file(self, path: str) -> int:
        """Import employees from a CSV/text file. Returns the number of imported employees."""
        try:
            lines = self._file_utils.read_text(path)
        except FileNotFoundError:
            raise ImportValidationError(f"文件不存在：{path}，导入已终止。")
        except OSError as exc:
            raise ImportValidationError(f"无法读取文件：{exc}，导入已终止。")
        employees = self.parse_lines(lines)
        self.employees = employees
        return len(employees)

    def parse_lines(self, lines: list[str]) -> list[dict]:
        """Parse raw lines into employee dictionaries. Raises ImportValidationError on error."""
        employees: list[dict] = []
        seen_ids: set[str] = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line)
            if first_data_line:
                first_data_line = False
                if self._looks_like_header(fields):
                    continue

            if len(fields) < 4:
                missing = self._missing_field_names(len(fields))
                raise ImportValidationError(
                    f"第{line_no}行格式错误：缺少字段（{missing}）。"
                    "每行必须包含 姓名、工号、参与积分、在职月数 四个字段。导入已终止。"
                )
            if len(fields) > 4:
                raise ImportValidationError(
                    f"第{line_no}行格式错误：字段数量为{len(fields)}，应为4个"
                    "（姓名、工号、参与积分、在职月数）。导入已终止。"
                )

            name, employee_id, score_text, tenure_text = fields
            if not name:
                raise ImportValidationError(f"第{line_no}行缺少字段：姓名。导入已终止。")
            if not employee_id:
                raise ImportValidationError(f"第{line_no}行缺少字段：工号。导入已终止。")
            if not employee_id.isdigit() or len(employee_id) < 2:
                raise ImportValidationError(
                    f"第{line_no}行工号格式错误：工号必须为至少两位数字。导入已终止。"
                )
            if employee_id in seen_ids:
                raise ImportValidationError(f"第{line_no}行工号重复：{employee_id}。导入已终止。")
            if not score_text:
                raise ImportValidationError(f"第{line_no}行缺少字段：参与积分。导入已终止。")
            if not tenure_text:
                raise ImportValidationError(f"第{line_no}行缺少字段：在职月数。导入已终止。")

            score = self._parse_non_negative_int(score_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "在职月数")

            seen_ids.add(employee_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": score,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise ImportValidationError("文件中没有有效的员工记录。导入已终止。")
        return employees

    @staticmethod
    def _split_fields(line: str) -> list[str]:
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _looks_like_header(fields: list[str]) -> bool:
        if not fields:
            return False
        first = fields[0].lower()
        if any(hint in first for hint in HEADER_NAME_HINTS):
            return True
        if len(fields) >= 3:
            third = fields[2].lower()
            if any(hint in third for hint in HEADER_SCORE_HINTS):
                return True
        return False

    @staticmethod
    def _missing_field_names(count: int) -> str:
        names = ["姓名", "工号", "参与积分", "在职月数"]
        return "、".join(names[count:]) if count < len(names) else "无"

    @staticmethod
    def _parse_non_negative_int(text: str, line_no: int, field_name: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise ImportValidationError(
                f"第{line_no}行格式错误：{field_name}必须为整数，实际为“{text}”。导入已终止。"
            )
        if value < 0:
            raise ImportValidationError(
                f"第{line_no}行数值错误：{field_name}不能为负数。导入已终止。"
            )
        return value

    # -------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee_id: str) -> str:
        """Department is the first two digits of the employee ID."""
        return employee_id[:2]

    def summary(self) -> dict:
        """Return total count, department ratios and points statistics."""
        total = len(self.employees)
        if total == 0:
            return {"total": 0, "departments": {}, "score": None}

        counts = Counter(self.department_of(e["employee_id"]) for e in self.employees)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        scores = [e["score"] for e in self.employees]
        score_stats = {
            "max": max(scores),
            "min": min(scores),
            "avg": sum(scores) / total,
        }
        return {"total": total, "departments": departments, "score": score_stats}

    def format_statistics(self) -> str:
        """Human-readable summary statistics."""
        stats = self.summary()
        if stats["total"] == 0:
            return "No employee data loaded."
        lines = [
            "",
            "EMPLOYEE LIST SUMMARY",
            "-" * 60,
            f"Total number of people: {stats['total']}",
            "",
            "Department headcount ratios (department = first 2 digits of employee ID):",
            f"  {'Dept':<8}{'Headcount':>12}{'Ratio':>12}",
        ]
        for dept, info in stats["departments"].items():
            lines.append(f"  {dept:<8}{info['count']:>12}{info['ratio'] * 100:>11.2f}%")
        score = stats["score"]
        lines.extend(
            [
                "",
                "Participation points distribution:",
                f"  Maximum: {score['max']}",
                f"  Minimum: {score['min']}",
                f"  Average: {score['avg']:.2f}",
            ]
        )
        return "\n".join(lines)

    # ----------------------------------------------------------- preview/query
    def preview(self, order: str = "desc", limit: int = 10) -> list[dict]:
        """Top N records sorted by length of employment (tenure)."""
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ordered[:limit]

    def format_preview(self, records: list[dict]) -> str:
        lines = [
            f"  {'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}",
        ]
        for idx, emp in enumerate(records, start=1):
            lines.append(
                f"  {idx:<5}{emp['name']:<16}{emp['employee_id']:<14}"
                f"{self.department_of(emp['employee_id']):<6}{emp['score']:<8}{emp['tenure']:<10}"
            )
        return "\n".join(lines)

    def query_by_id(self, employee_id: str) -> dict | None:
        """Precise query by employee ID."""
        target = employee_id.strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return dict(emp)
        return None
