"""Employee list management: import, statistics, preview and query."""

from utils.file_utils import FileUtils, get_department


class EmployeeManager:
    """Holds the imported employee list and provides management functions."""

    def __init__(self, file_utils: FileUtils = None):
        self._file_utils = file_utils or FileUtils()
        self.employees = []

    def load(self, path: str) -> int:
        """Import employees from file. Raises ValueError/FileNotFoundError on failure."""
        self.employees = self._file_utils.read_employees(path)
        return len(self.employees)

    def has_data(self) -> bool:
        return bool(self.employees)

    def department_ratios(self) -> dict:
        """Return {department: (headcount, ratio)} based on employee ID prefix."""
        total = len(self.employees)
        counts = {}
        for emp in self.employees:
            dept = get_department(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        return {
            dept: (count, count / total if total else 0.0)
            for dept, count in sorted(counts.items())
        }

    def score_stats(self) -> tuple:
        """Return (max, min, average) of participation points."""
        scores = [e["score"] for e in self.employees]
        if not scores:
            return (0, 0, 0.0)
        return (max(scores), min(scores), sum(scores) / len(scores))

    def print_summary(self) -> None:
        """Print import summary statistics."""
        if not self.has_data():
            print("暂无员工数据。")
            return
        print("\n===== 员工名单统计 =====")
        print(f"员工总人数: {len(self.employees)}")
        print("部门人数占比:")
        for dept, (count, ratio) in self.department_ratios().items():
            print(f"  部门 {dept}: {count} 人 ({ratio * 100:.2f}%)")
        max_s, min_s, avg_s = self.score_stats()
        print("参与积分分布:")
        print(f"  最大值: {max_s}")
        print(f"  最小值: {min_s}")
        print(f"  平均值: {avg_s:.2f}")

    def preview(self, descending: bool = False, limit: int = 10) -> list:
        """Return the top `limit` records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def print_preview(self, descending: bool = False) -> None:
        if not self.has_data():
            print("暂无员工数据。")
            return
        order = "降序" if descending else "升序"
        print(f"\n===== 入职月数{order}前 10 条记录 =====")
        for i, e in enumerate(self.preview(descending), 1):
            print(
                f"{i:>2}. {e['name']} | 工号 {e['employee_id']} | "
                f"积分 {e['score']} | 入职月数 {e['tenure']}"
            )

    def query(self, employee_id: str):
        """Return the employee dict with the exact employee ID, or None."""
        for e in self.employees:
            if e["employee_id"] == employee_id:
                return e
        return None
