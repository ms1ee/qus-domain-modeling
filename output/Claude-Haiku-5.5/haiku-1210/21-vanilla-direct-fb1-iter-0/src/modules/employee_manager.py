"""Employee list import, statistics, preview and query."""

from utils.file_utils import FileUtils

HEADER_KEYWORDS = (
    "name", "employee", "points", "tenure", "score",
    "姓名", "工号", "员工", "积分", "工龄",
)
FIELD_HINT = "姓名,员工编号,参与积分,工作年限(月)"
PREVIEW_SIZE = 10


class EmployeeImportError(ValueError):
    """Raised when the employee file cannot be parsed."""


class EmployeeManager:
    """Manages the loaded employee list."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employees: list[dict] = []

    # ------------------------------------------------------------------ import
    def import_file(self, file_path: str) -> int:
        """Import employees from a CSV/TXT file. Returns the number of records loaded."""
        lines = self.file_utils.read_lines(file_path)
        self.employees = self.parse_lines(lines)
        return len(self.employees)

    def parse_lines(self, lines: list[str]) -> list[dict]:
        """Parse raw text lines into employee dictionaries."""
        employees: list[dict] = []
        seen_ids: set[str] = set()
        first_content_line = True

        for line_no, raw in enumerate(lines, 1):
            text = raw.strip().lstrip("\ufeff").strip()
            if not text:
                continue

            fields = self._split(text)

            if first_content_line:
                first_content_line = False
                if (
                    len(fields) == 4
                    and not self._is_non_negative_int(fields[2])
                    and any(keyword in text.lower() for keyword in HEADER_KEYWORDS)
                ):
                    continue  # header row

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段缺失，每行应包含 {FIELD_HINT} 四个字段。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段过多，每行应仅包含 {FIELD_HINT} 四个字段。"
                )

            name, employee_id, score_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{line_no}行格式错误：姓名字段缺失。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行格式错误：员工编号字段缺失。")
            if not score_text:
                raise EmployeeImportError(f"第{line_no}行格式错误：参与积分字段缺失。")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行格式错误：工作年限字段缺失。")
            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：员工编号至少需要 2 位，用于确定所属部门。"
                )

            score = self._parse_non_negative_int(score_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工作年限")

            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行错误：员工编号 {employee_id} 重复。")
            seen_ids.add(employee_id)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split(text: str) -> list[str]:
        normalized = text.replace("，", ",")
        for separator in (",", "\t", ";"):
            if separator in normalized:
                return [part.strip() for part in normalized.split(separator)]
        return normalized.split()

    @staticmethod
    def _is_non_negative_int(text: str) -> bool:
        return text.strip().isdecimal()

    def _parse_non_negative_int(self, text: str, line_no: int, label: str) -> int:
        value = text.strip()
        if not self._is_non_negative_int(value):
            raise EmployeeImportError(f"第{line_no}行格式错误：{label}必须为非负整数。")
        return int(value)

    # -------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee_id: str) -> str:
        """Department code is the first 2 digits of the employee ID."""
        return employee_id[:2]

    def get_statistics(self) -> dict:
        """Return summary statistics for the loaded employees."""
        total = len(self.employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": 0,
                "score_min": 0,
                "score_avg": 0.0,
            }

        dept_counts: dict[str, int] = {}
        for employee in self.employees:
            dept = self.department_of(employee["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1

        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(dept_counts.items())
        }
        scores = [employee["score"] for employee in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_statistics(self) -> None:
        """Print summary statistics to the terminal."""
        stats = self.get_statistics()
        print("=== Employee Statistics ===")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios:")
        for dept, info in stats["departments"].items():
            print(f"  Dept {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        print(
            "Participation points - "
            f"max: {stats['score_max']}, min: {stats['score_min']}, "
            f"average: {stats['score_avg']:.2f}"
        )

    # ----------------------------------------------------------- preview/query
    def preview(self, order: str = "desc") -> list[dict]:
        """Return the top 10 records sorted by length of employment."""
        descending = order != "asc"
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=descending)
        return ordered[:PREVIEW_SIZE]

    def query_by_id(self, employee_id: str) -> dict | None:
        """Return the employee with the exact employee ID, or None."""
        target = (employee_id or "").strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
