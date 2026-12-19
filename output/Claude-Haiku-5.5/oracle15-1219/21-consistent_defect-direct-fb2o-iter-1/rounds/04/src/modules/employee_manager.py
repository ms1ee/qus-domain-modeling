"""Employee list import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list file is malformed. Carries a Chinese message."""


class EmployeeManager:
    """Manages the employee list lifecycle."""

    HEADER_KEYWORDS = {"name", "姓名"}
    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> list:
        """Import an employee list from a CSV/text file."""
        lines = FileUtils().read_lines(path)
        self.employees = self.parse_lines(lines)
        return self.employees

    def parse_lines(self, lines) -> list:
        """Parse raw text lines into employee dictionaries.

        Each record: name, employee_id, participation points (int), length of employment (months, int).
        Any format problem raises EmployeeImportError and terminates the import.
        """
        employees = []
        seen_ids = set()
        first_data_line = True

        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split(line)

            if first_data_line:
                first_data_line = False
                if fields and fields[0].strip().lower() in self.HEADER_KEYWORDS:
                    continue

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：字段缺失（需要姓名、工号、参与积分、在司月数共4个字段）。导入已终止。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：字段过多（需要姓名、工号、参与积分、在司月数共4个字段）。导入已终止。"
                )

            name, emp_id, score_s, tenure_s = [f.strip() for f in fields]
            if not name or not emp_id or not score_s or not tenure_s:
                raise EmployeeImportError(f"第{lineno}行存在缺失字段。导入已终止。")
            if len(emp_id) < 2 or not emp_id.isalnum():
                raise EmployeeImportError(f"第{lineno}行工号格式错误（工号至少2位且仅包含字母或数字）。导入已终止。")
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{lineno}行工号 {emp_id} 重复。导入已终止。")
            try:
                score = int(score_s)
            except ValueError:
                raise EmployeeImportError(f"第{lineno}行参与积分必须为整数。导入已终止。")
            try:
                tenure = int(tenure_s)
            except ValueError:
                raise EmployeeImportError(f"第{lineno}行在司月数必须为整数。导入已终止。")
            if tenure < 0:
                raise EmployeeImportError(f"第{lineno}行在司月数不能为负数。导入已终止。")

            seen_ids.add(emp_id)
            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("名单为空，没有可导入的记录。导入已终止。")
        return employees

    @staticmethod
    def _split(line: str) -> list:
        normalized = line.replace("，", ",")
        if "\t" in normalized:
            return normalized.split("\t")
        if "," in normalized:
            return normalized.split(",")
        return normalized.split()

    # ------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee: dict) -> str:
        """Department code is the first 2 characters of the employee ID."""
        return employee["employee_id"][:2]

    def compute_statistics(self, employees: list) -> dict:
        """Compute total headcount, department ratios and points distribution."""
        total = len(employees)
        counts = Counter(self.department_of(e) for e in employees)
        departments = {}
        for dept in sorted(counts):
            departments[dept] = {
                "count": counts[dept],
                "ratio": (counts[dept] / total * 100) if total else 0.0,
            }
        scores = [e["score"] for e in employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else None,
            "score_min": min(scores) if scores else None,
            "score_avg": round(sum(scores) / total, 2) if total else None,
        }

    def print_statistics(self, employees: list) -> None:
        """Print summary statistics of the employee list."""
        stats = self.compute_statistics(employees)
        print("\n========== 名单统计 ==========")
        print(f"总人数：{stats['total']}")
        print("部门人数及占比（部门取工号前两位）：")
        for dept, info in stats["departments"].items():
            print(f"  部门 {dept}: {info['count']} 人 ({info['ratio']:.2f}%)")
        print("参与积分分布：")
        print(f"  最大值：{stats['score_max']}")
        print(f"  最小值：{stats['score_min']}")
        print(f"  平均值：{stats['score_avg']}")
        print("==============================")

    # ---------------------------------------------------------- preview/query
    def preview(self, employees: list, descending: bool = False) -> list:
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    @staticmethod
    def find_by_id(employees: list, employee_id: str):
        """Return the employee with the exact ID, or None."""
        for employee in employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None
