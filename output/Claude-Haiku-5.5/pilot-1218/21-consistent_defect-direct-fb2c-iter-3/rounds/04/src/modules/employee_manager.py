"""Employee list management: import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.file_utils = FileUtils()
        self.employees = []

    def import_file(self, path: str) -> int:
        """Import employee list; raises ValueError on format problems."""
        self.employees = self.file_utils.parse_employee_file(path)
        return len(self.employees)

    @staticmethod
    def department_of(employee_id: str) -> str:
        return str(employee_id)[:2]

    def statistics(self) -> dict:
        """Return summary statistics of the loaded list."""
        total = len(self.employees)
        dept_counter = Counter(self.department_of(e["employee_id"]) for e in self.employees)
        dept_ratios = {
            dept: {"count": count, "ratio": count / total if total else 0.0}
            for dept, count in sorted(dept_counter.items())
        }
        scores = [e["score"] for e in self.employees]
        score_stats = {
            "max": max(scores) if scores else None,
            "min": min(scores) if scores else None,
            "avg": sum(scores) / total if total else None,
        }
        return {"total": total, "departments": dept_ratios, "score": score_stats}

    def format_statistics(self) -> str:
        stats = self.statistics()
        lines = ["==== 名单统计信息 ====", f"总人数：{stats['total']}", "部门人数占比："]
        for dept, info in stats["departments"].items():
            lines.append(f"  部门 {dept}：{info['count']} 人（{info['ratio'] * 100:.2f}%）")
        score = stats["score"]
        if score["max"] is not None:
            lines.append("参与积分分布：")
            lines.append(f"  最大值：{score['max']}")
            lines.append(f"  最小值：{score['min']}")
            lines.append(f"  平均值：{score['avg']:.2f}")
        return "\n".join(lines)

    def preview(self, descending: bool = False) -> list:
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def find_by_id(self, employee_id: str):
        """Exact match on employee ID; returns the record or None."""
        for employee in self.employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None

    @staticmethod
    def format_employee_rows(rows: list) -> str:
        lines = []
        for index, e in enumerate(rows, start=1):
            lines.append(
                f"{index:>3}. 姓名：{e['name']}  工号：{e['employee_id']}  "
                f"部门：{EmployeeManager.department_of(e['employee_id'])}  "
                f"积分：{e['score']}  工龄：{e['tenure']}个月"
            )
        return "\n".join(lines) if lines else "（无记录）"
